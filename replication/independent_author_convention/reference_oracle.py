"""Observable, unchanged-source oracle for the supplementary online experiments.

This is a reference executor, not an independent implementation. It instruments
function boundaries and list append calls without changing original notebook
source. The synthetic execution stops immediately before its offline DP call.
"""
from __future__ import annotations
from pathlib import Path
import contextlib
import copy
import functools
import hashlib
import io
import json
import os
import random
import sys
import time
import warnings

import numpy as np
import pandas as pd

BASE=Path(__file__).resolve().parent
PACKAGE=BASE.parent/'gong-revised/inputs/official'
PINNED_NOTEBOOK_SHA256={
    'synthetic':'a34719ac8173f546dd55755233b151eb47020ee6104c8fc85bcad69b077e83b4',
    'rossmann':'95fff51814034324257db4e808a6e78516ccb4618467d4a002c6e160939230dd'}
PINNED_ROSSMANN_CSV_SHA256='f6e4597c142d7d909a13d53b68a8e85c00b9a4c7b5ff40adbb37d6829cc1f4cc'


def native(value):
    if isinstance(value,np.ndarray):return value.tolist()
    if isinstance(value,np.generic):return value.item()
    if isinstance(value,dict):return {str(k):native(v) for k,v in value.items()}
    if isinstance(value,(tuple,list)):return [native(v) for v in value]
    return value


def json_hash(value):
    return hashlib.sha256(json.dumps(native(value),sort_keys=True,separators=(',',':')).encode()).hexdigest()


def state_hashes(Q,V,A,arm_cost,W):
    return {'Q_sha256':hashlib.sha256(np.ascontiguousarray(np.asarray(Q,dtype='<f8')).tobytes()).hexdigest(),
            'V_sha256':hashlib.sha256(np.ascontiguousarray(np.asarray(V,dtype='<f8')).tobytes()).hexdigest(),
            'A_sha256':json_hash(A),'arm_cost_sha256':json_hash(arm_cost),'W_sha256':json_hash(W)}


def _state(Q,V,A,arm_cost,W,snapshots):
    result=state_hashes(Q,V,A,arm_cost,W)
    if snapshots:
        result.update(Q=np.array(Q,copy=True),V=np.array(V,copy=True),
                      A=copy.deepcopy(A),arm_cost=copy.deepcopy(arm_cost),W=list(W))
    return result


def _global_state(namespace,snapshots):
    values={key:namespace[key] for key in ('A','W','arm_cost','start_t','start_x','start_threshold','cost_list','hql_cost')}
    # Recorder.append observes source execution; never invoke it while copying.
    values['cost_list']=list(namespace['cost_list'])
    values['Q']=namespace['HQL_Q_dict'];values['V']=namespace['HQL_V_dict']
    if snapshots:return copy.deepcopy(values)
    result={key:native(value) for key,value in values.items() if key not in ('Q','V','A','arm_cost','W')}
    result.update(Q={k:hashlib.sha256(np.ascontiguousarray(v,dtype='<f8').tobytes()).hexdigest() for k,v in values['Q'].items()},
                  V={k:hashlib.sha256(np.ascontiguousarray(v,dtype='<f8').tobytes()).hexdigest() for k,v in values['V'].items()},
                  A_sha256=json_hash(values['A']),arm_cost_sha256=json_hash(values['arm_cost']),W_sha256=json_hash(values['W']))
    return result


def run_reference(dataset,seed=0,frame=None,demand=None,advice=False,snapshots=True,
                  package_dir=None,event_callback=None):
    """Return one selected policy, plus both policies for Rossmann.

    Returned keys: trace(DataFrame), events(update boundaries), scheduler_events
    (shift-HQL call boundaries), init/final(global states), demand(first T),
    source_demand(full original generation), metadata. Phases/arms zero based;
    day one based. Recorded costs are positive, final cost_list is raw negative.

    frame/demand are optional identity assertions against original data, not
    hidden interventions. For Rossmann frame means processed chronological
    Store-2 rows after discarding four; original CSV is still read verbatim.
    snapshots=False retains exact hashes instead of the full state arrays.
    event_callback(policy,section,event) observes each immutable captured event.
    """
    if dataset not in ('synthetic','rossmann'):raise ValueError(dataset)
    package=Path(package_dir) if package_dir is not None else PACKAGE
    path=package/('final_synthetic.ipynb' if dataset=='synthetic' else 'final_rossman.ipynb')
    original_bytes=path.read_bytes();notebook=json.loads(original_bytes)
    assert hashlib.sha256(original_bytes).hexdigest()==PINNED_NOTEBOOK_SHA256[dataset], 'Official notebook differs from pinned source'
    if dataset=='rossmann':
        assert hashlib.sha256((package/'rossman.csv').read_bytes()).hexdigest()==PINNED_ROSSMANN_CSV_SHA256,'Official CSV differs from pinned source'
    sources={i:''.join(c.get('source',[])) for i,c in enumerate(notebook['cells']) if c['cell_type']=='code'}
    cut=None
    if dataset=='synthetic':
        markers=[i for i,s in sources.items() if 'opt_policy=DP()' in s]
        assert len(markers)==1
        cut=markers[0]
        sources={i:(s[:s.index('opt_policy=DP()')] if i==cut else s) for i,s in sources.items() if i<=cut}
    stages={}
    for i,source in sources.items():
        if 'def shift_HQL(' in source:
            append_lines=[n for n,line in enumerate(source.splitlines(),1) if 'cost_list.append(cost)' in line]
            assert len(append_lines)==3
            stages.update({(f'original-{dataset}-cell-{i}',n):stage
                           for n,stage in zip(append_lines,('drain_wait','phase_alignment','run'))})
    policies={};selected='advice' if advice else 'no_advice'
    if dataset=='synthetic' and advice:raise ValueError('Original synthetic experiment has no advice run')

    def emit(section,event):
        policy=namespace['cost_list'].policy
        policies[policy][section].append(event)
        if event_callback is not None:event_callback(policy,section,event)

    class Recorder(list):
        def __init__(self,values,policy):
            super().__init__(values);self.policy=policy
            policies[policy]={'daily':[],'events':[],'scheduler_events':[]}

        def append(self,value):
            caller=sys._getframe(1);local,glob=caller.f_locals,caller.f_globals
            assert caller.f_code.co_name=='shift_HQL'
            stage=stages[(caller.f_code.co_filename,caller.f_lineno)]
            t=int(local['t'] if stage=='run' else local['start_t'])
            previous=policies[self.policy]['daily']
            opening=float(previous[-1]['code_inventory_after']) if previous else 0.
            previous.append({'day':t+1,'phase':t%int(glob['H']),'arm':int(local['w']),
                             'block_phase':int(local['phase']),'stage':stage,'opening':opening,
                             'target':float(local['y']),'demand':float(glob['demand'][t]),
                             'recorded_cost':-float(value),'code_inventory_after':float(local['x'])})
            super().append(value)

    class Namespace(dict):
        def __init__(self):
            super().__init__(__name__='original_reference');self.policy_index=0

        def __setitem__(self,key,value):
            if key=='cost_list' and isinstance(value,list) and not isinstance(value,Recorder):
                if self.policy_index:
                    # Original Rossmann's second run resets the full learner.
                    policies['no_advice']['final']=_global_state(self,snapshots)
                label=('no_advice','advice')[self.policy_index]
                self.policy_index+=1;value=Recorder(value,label)
            if key=='shift_HQL_update' and callable(value):
                original=value
                @functools.wraps(original)
                def observed_update(*args,**kwargs):
                    w,episode,phase,opening,start,Q,V,A=args[:8]
                    k=2**int(phase)-1+int(episode)
                    metadata={'type':'update','arm':int(w),'block_phase':int(phase),
                              'episode_in_block':int(episode),'k':k,'alpha':float(self['alpha'][k]),
                              'source_start_t':int(start),'costs_recorded':len(self['cost_list'])}
                    emit('events',{**metadata,'when':'before',**_state(Q,V,A,self['arm_cost'],self['W'],snapshots)})
                    answer=original(*args,**kwargs)
                    emit('events',{**metadata,'when':'after','signal':bool(answer[2]),
                                   **_state(answer[0],answer[1],A,self['arm_cost'],self['W'],snapshots)})
                    return answer
                value=observed_update
            if key=='shift_HQL' and callable(value):
                original=value
                @functools.wraps(original)
                def observed_call(*args,**kwargs):
                    w,W,phase,start,threshold,opening,Q,V,A=args[:9]
                    policy=self['cost_list'].policy
                    if 'init' not in policies[policy]:policies[policy]['init']=_global_state(self,snapshots)
                    metadata={'type':'call','arm':int(w),'block_phase':int(phase),
                              'start_t':int(start),'start_x':float(opening),
                              'start_threshold':float(threshold),'costs_recorded':len(self['cost_list'])}
                    emit('scheduler_events',{**metadata,'when':'before',**_state(Q,V,A,self['arm_cost'],W,snapshots)})
                    answer=original(*args,**kwargs)
                    emit('scheduler_events',{**metadata,'when':'after',
                         'returned_t':int(answer[0]),'returned_total_cost':float(answer[1]),
                         'returned_threshold':float(answer[2]),'returned_x':float(answer[3]),
                         'signal':bool(answer[6]),
                         **_state(answer[4],answer[5],A,self['arm_cost'],W,snapshots)})
                    return answer
                value=observed_call
            super().__setitem__(key,value)

    namespace=Namespace()
    original_read=pd.read_csv
    def redirected(path_arg,*args,**kwargs):
        if str(path_arg)=='rossman.csv':return original_read(package/'rossman.csv',*args,**kwargs)
        return original_read(path_arg,*args,**kwargs)
    import matplotlib.pyplot as plt
    old_show,old_save,old_figsave=plt.show,plt.savefig,plt.Figure.savefig
    old_figures=set(plt.get_fignums());old_rng=np.random.get_state();old_random=random.getstate()
    output=io.StringIO();started=time.time()
    try:
        np.random.seed(int(seed));random.seed(int(seed))
        pd.read_csv=redirected
        plt.show=lambda *a,**k:None;plt.savefig=lambda *a,**k:None;plt.Figure.savefig=lambda *a,**k:None
        with contextlib.redirect_stdout(output),warnings.catch_warnings(record=True) as caught:
            warnings.simplefilter('always')
            for i,source in sources.items():
                if source.strip():exec(compile(source,f'original-{dataset}-cell-{i}','exec'),namespace)
    finally:
        pd.read_csv=original_read
        plt.show,plt.savefig,plt.Figure.savefig=old_show,old_save,old_figsave
        np.random.set_state(old_rng);random.setstate(old_random)
        for fig in set(plt.get_fignums())-old_figures:plt.close(fig)
    last='advice' if dataset=='rossmann' else 'no_advice'
    policies[last]['final']=_global_state(namespace,snapshots)
    source_demand=np.asarray(namespace['demand'],dtype=float)
    T=int(namespace['T'])
    if demand is not None:np.testing.assert_array_equal(np.asarray(demand)[:T],source_demand[:T])
    if frame is not None:
        if dataset!='rossmann':raise ValueError('frame applies only to Rossmann')
        np.testing.assert_array_equal(np.floor(frame.Sales.to_numpy(float)/20.),source_demand[:T])
    for policy,data in policies.items():
        data['trace']=pd.DataFrame(data.pop('daily'))
        data['demand']=source_demand[:T].copy();data['source_demand']=source_demand.copy()
        assert data['trace'].day.tolist()==list(range(1,T+1))
    assert path.read_bytes()==original_bytes,'Official notebook was modified'
    metadata={'dataset':dataset,'seed':int(seed),'snapshots':bool(snapshots),'T':T,'H':int(namespace['H']),
              'original_notebook_sha256':hashlib.sha256(original_bytes).hexdigest(),
              'source_cells':[i for i in sources],
              'synthetic_offline_cut_cell':cut,
              'source_cell_hashes':{str(i):hashlib.sha256(s.encode()).hexdigest() for i,s in sources.items()},
              'source_unchanged':True,'elapsed_seconds':time.time()-started,'stdout':output.getvalue(),
              'warnings':sorted(set(f'{type(w.message).__name__}: {w.message}' for w in caught))}
    result={**policies[selected],'metadata':metadata,'policies':policies}
    return result


def _difference(reference,candidate,path=''):
    if isinstance(reference,np.ndarray):
        other=np.asarray(candidate)
        if reference.shape!=other.shape:return {'path':path,'reason':'array shape','reference_shape':list(reference.shape),'candidate_shape':list(other.shape)}
        numeric_nan=reference.dtype.kind in 'fc' and other.dtype.kind in 'fc'
        same=np.array_equal(reference,other,equal_nan=True) if numeric_nan else np.array_equal(reference,other)
        if not same:
            bad=~((reference==other)|(np.isnan(reference)&np.isnan(other))) if numeric_nan else reference!=other
            first=tuple(int(i) for i in np.argwhere(bad)[0])
            return {'path':path,'reason':'array values','first_index':list(first),
                    'reference':native(reference[first]),'candidate':native(other[first]),
                    'max_abs_difference':float(np.max(np.abs(reference-other))) if reference.dtype.kind in 'fciub' else None}
        return None
    if isinstance(reference,dict):
        # Candidate may include extra diagnostic fields; every reference field
        # is still required and compared, including every source-state entry.
        for key,value in reference.items():
            candidate_key=key if key in candidate else str(key)
            if candidate_key not in candidate:return {'path':path+'.'+str(key),'reason':'missing key'}
            diff=_difference(value,candidate[candidate_key],path+'.'+str(key))
            if diff:return diff
        return None
    if isinstance(reference,(list,tuple)):
        if len(reference)!=len(candidate):return {'path':path,'reason':'length','reference_length':len(reference),'candidate_length':len(candidate)}
        for i,(a,b) in enumerate(zip(reference,candidate)):
            diff=_difference(a,b,f'{path}[{i}]')
            if diff:return diff
        return None
    if reference!=candidate:return {'path':path,'reason':'scalar value','reference':native(reference),'candidate':native(candidate)}
    return None


def compare_runs(reference,candidate,diff_dir=None):
    """Exact, full-state comparison; returns the first mismatch and optional dump.

    With snapshots=True this checks each array/list element, in addition to all
    hash and metadata fields. No tolerance-based claim of exactness is made.
    """
    checked={}
    for section in ('demand','source_demand','init','trace','events','scheduler_events','final'):
        a,b=reference[section],candidate.get(section)
        if section=='trace':
            a={col:a[col].to_numpy() for col in a.columns}
            if isinstance(b,pd.DataFrame):b={col:b[col].to_numpy() for col in b.columns}
        if b is None:diff={'path':section,'reason':'missing section'}
        else:diff=_difference(a,b,section)
        checked[section]=diff is None
        if diff:
            result={'matched':False,'checked':checked,'first_difference':diff}
            if diff_dir is not None:
                directory=Path(diff_dir);directory.mkdir(parents=True,exist_ok=True)
                (directory/'first_difference.json').write_text(json.dumps(native(result),indent=2)+'\n')
                # Preserve full offending section for forensic comparison. This
                # is written only on mismatch and can be large for event lists.
                (directory/'reference_section.json').write_text(json.dumps(native(a),indent=2)+'\n')
                (directory/'candidate_section.json').write_text(json.dumps(native(b),indent=2)+'\n')
            return result
    return {'matched':True,'checked':checked,'update_events_compared':len(reference['events']),
            'scheduler_events_compared':len(reference['scheduler_events']),
            'days_compared':len(reference['trace'])}


if __name__=='__main__':
    import argparse
    parser=argparse.ArgumentParser()
    parser.add_argument('--dataset',choices=('synthetic','rossmann'),default='synthetic')
    parser.add_argument('--seed',type=int,default=0)
    parser.add_argument('--digests-only',action='store_true')
    args=parser.parse_args()
    reference=run_reference(args.dataset,args.seed,snapshots=not args.digests_only)
    summary={'metadata':reference['metadata'],'policies':{
        p:{'cost':float(r['trace'].recorded_cost.sum()),'days':len(r['trace']),
           'update_events':len(r['events']),'scheduler_events':len(r['scheduler_events'])}
        for p,r in reference['policies'].items()}}
    out=BASE/'ownrefresults';out.mkdir(exist_ok=True)
    (out/f'{args.dataset}_seed{args.seed}_summary.json').write_text(json.dumps(summary,indent=2)+'\n')
    print(json.dumps(summary,indent=2))
