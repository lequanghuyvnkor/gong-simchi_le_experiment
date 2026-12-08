"""Independent implementation of the supplementary experimental conventions.

AUTHOR_EXPERIMENT is an executable description of the provided experiment,
including its documented bookkeeping and indexing quirks.  It is deliberately
separate from the physically consistent / theoretical HQL interpretation.
No original notebook functions or source are imported or executed here.
"""
from __future__ import annotations

from dataclasses import dataclass, asdict
from copy import deepcopy
import hashlib
import json
import math
import numpy as np
import pandas as pd


def _array_hash(value):
    return hashlib.sha256(np.ascontiguousarray(value, dtype='<f8').tobytes()).hexdigest()


def _json_hash(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(',', ':')).encode()).hexdigest()


@dataclass(frozen=True)
class AuthorConvention:
    dataset: str
    H: int
    T: int
    upper: float
    step: float
    alpha_denominator_offset: int
    confidence_multiplier: float
    profile: str = 'AUTHOR_EXPERIMENT'

    @property
    def grid(self):
        return np.arange(0, self.upper, self.step)

    def alpha(self, k):
        return (self.H + 1) / (self.H + k + self.alpha_denominator_offset)


@dataclass(frozen=True)
class ExperimentOptions:
    """Declared post-parity sensitivities; all false reproduces the supplement.

    These options are for controlled attribution after baseline agreement.
    They do not assert that the resulting profile implements the paper's
    complete theoretical algorithm.
    """
    phasewait_inventory_correct: bool = False
    phasewait_no_order: bool = False
    actual_episode_start: bool = False
    synthetic_alpha_first_one: bool = False


def synthetic_source_demands(seed=0, T=5000):
    """Full author-length demand sequence, not only the online prefix."""
    rng = np.random.RandomState(int(seed))
    periods = 2 ** math.ceil(math.log(T, 2))
    means = (9, 4, 1, 0, 6)
    return np.asarray([max(means[t % 5] + rng.randint(-10, 11) / 10, 0)
                       for t in range(periods * 5)])


def rossmann_source_demands(frame):
    """frame must already be Store 2, chronological, with first four removed."""
    return np.asarray([np.floor(d / 20) for d in frame['Sales']], dtype=float)


class AuthorConventionExperiment:
    """Stateful implementation with explicit scheduler, update, and store paths."""
    def __init__(self, convention, demand, advice=False, snapshots=True, options=None):
        self.spec = convention
        self.grid = convention.grid
        self.demand = np.asarray(demand)
        if len(self.demand) < convention.T:
            raise ValueError('The source demand must cover all experiment days')
        self.snapshots = bool(snapshots)
        self.options = options or ExperimentOptions()
        h, n = convention.H, len(self.grid)
        # The extra unused dictionary entry and terminal row mirror the input
        # experiment's state dimensions and are useful for exact comparisons.
        self.q_tables = {w: np.zeros((h + 1, n)) for w in range(h + 1)}
        self.v_tables = {w: np.zeros((h + 1, n)) for w in range(h + 1)}
        self.candidates = {w: [list(range(n)) for _ in range(h)] for w in range(h)}
        if advice:
            if h != 7:
                raise ValueError('Advice is specified only for Rossmann')
            for rows in self.candidates.values():
                for phase, exclusive_limit in ((0, 247), (5, 427), (6, 378)):
                    rows[phase] = list(range(len(np.arange(0, exclusive_limit))))
        self.live = list(range(h))
        self.arm_history = [[] for _ in range(h + 1)]
        self.thresholds = np.zeros(h + 1) + convention.upper
        self.clock = 0
        self.inventory = 0
        self.hql_cost = 0
        self.cost_list = []
        self.daily = []
        self.events = []
        self.scheduler_events = []
        self.advice = bool(advice)

    def _state(self, q, v, callers_live):
        state = {
            'Q_sha256': _array_hash(q), 'V_sha256': _array_hash(v),
            'A_sha256': _json_hash(self.candidates),
            'arm_cost_sha256': _json_hash(self.arm_history),
            'W_sha256': _json_hash(callers_live)
        }
        if self.snapshots:
            state.update(Q=q.copy(), V=v.copy(), A=deepcopy(self.candidates),
                         arm_cost=deepcopy(self.arm_history), W=list(callers_live))
        return state

    def _update_event(self, when, arm, block_phase, episode, block_start, q, v, live, signal=None):
        k = 2 ** block_phase - 1 + episode
        row = dict(type='update', when=when, arm=arm, block_phase=block_phase,
                   episode_in_block=episode, k=k, alpha=self.spec.alpha(k),
                   source_start_t=block_start, costs_recorded=len(self.cost_list),
                   **self._state(q, v, live))
        if signal is not None:
            row['signal'] = bool(signal)
        self.events.append(row)

    def _call_event(self, when, arm, phase, start_t, start_x, start_threshold, live,
                    q, v, returned=None, driver=0, costs_recorded=None):
        row = dict(type='call', when=when, arm=arm, block_phase=phase,
                   start_t=start_t, start_x=float(start_x),
                   start_threshold=float(start_threshold), driver=driver,
                   costs_recorded=len(self.cost_list) if costs_recorded is None else costs_recorded,
                   **self._state(q, v, live))
        if returned is not None:
            t, total, threshold, x, _, _, signal = returned
            row['returned_total_cost'] = float(total)
            row['returned_t'] = int(t)
            row['returned_x'] = float(x)
            row['returned_threshold'] = float(threshold)
            row['signal'] = bool(signal)
        self.scheduler_events.append(row)

    def _append_day(self, t, arm, block_phase, stage, opening, target, after, reward):
        self.cost_list.append(reward)
        self.daily.append(dict(day=int(t + 1), phase=int(t % self.spec.H),
                               arm=int(arm), block_phase=int(block_phase), stage=stage,
                               opening=float(opening), target=float(target),
                               demand=float(self.demand[t]), recorded_cost=float(-reward),
                               code_inventory_after=float(after)))

    def _closest_index(self, stock):
        # Preserve the source helper's nearest-distance search after replacing
        # points below stock by zero, including ties and out-of-range behavior.
        if stock <= 0:
            return 0
        transformed = [0 if point < stock else point for point in self.grid]
        return min(range(len(transformed)), key=lambda i: abs(transformed[i] - stock))

    def _learn(self, arm, episode, phase, block_start, q, v):
        """One complete source-convention update; caller supplies its stale block start."""
        h = self.spec.H
        k = 2 ** phase - 1 + episode
        alpha = self.spec.alpha(k)
        phase_order = list(range(arm, h)) + list(range(arm))
        for local in range(h - 1, -1, -1):
            real_phase = phase_order[local]
            best, best_index = -999, 0
            for action in self.candidates[arm][real_phase]:
                if action > max(self.candidates[arm][arm]):
                    continue
                tau = block_start + local
                if tau >= self.spec.T - 1:
                    return q.copy(), v.copy(), True
                remaining = self.grid[action] - self.demand[tau]
                reward = min(self.grid[action], self.demand[tau]) - max(0, remaining)
                remaining = max(remaining, 0)
                tau += 1
                while remaining > self.grid[self.candidates[arm][tau % h][-1]] and tau < self.spec.T:
                    if tau % h == arm:
                        q[real_phase, action] = q[real_phase, action] * (1 - alpha) + alpha * reward
                        break
                    old_stock = remaining
                    remaining -= self.demand[tau]
                    reward += min(old_stock, self.demand[tau]) - max(0, remaining)
                    remaining = max(remaining, 0)
                    tau += 1
                if remaining <= self.grid[self.candidates[arm][tau % h][-1]] and tau < self.spec.T:
                    next_phase = tau % h
                    if next_phase == 0:
                        next_phase = arm
                    continuation = v[next_phase % h, self._closest_index(remaining)]
                    q[real_phase, action] = q[real_phase, action] * (1 - alpha) + alpha * (reward + continuation)
                if q[real_phase, action] >= best:
                    best_index = action
                    best = q[real_phase, action]

            # The experimental extension is a prefix maximum followed by the
            # original Q row, rather than a general feasible suffix maximum.
            v[real_phase, :best_index] = best
            v[real_phase, best_index:] = q[real_phase, best_index:]
            radius = self.spec.confidence_multiplier * np.sqrt(h ** 2) / np.sqrt(k + 1)
            retained = [a for a in self.candidates[arm][real_phase]
                        if best - q[real_phase, a] < radius]
            if not retained:
                return q.copy(), v.copy(), False
            self.candidates[arm][real_phase] = retained
            for phase_to_trim in range(h):
                limited = [a for a in self.candidates[arm][phase_to_trim]
                           if a <= max(self.candidates[arm][arm])]
                if not limited:
                    return q.copy(), v.copy(), False
                self.candidates[arm][phase_to_trim] = limited
        return q.copy(), v.copy(), True

    def _block(self, arm, live, block_phase, start_t, entry_threshold, start_x, q, v):
        h, horizon = self.spec.H, self.spec.T
        x = start_x
        total = 0
        while x > entry_threshold and start_t < horizon:
            before = x
            y = x
            x -= self.demand[start_t]
            reward = -abs(y - self.demand[start_t])
            x = max(x, 0)
            total += reward
            self._append_day(start_t, arm, block_phase, 'drain_wait', before, y, x, reward)
            start_t += 1
        while start_t % h != arm % h and start_t < horizon:
            before = x
            y = max(x, self.grid[max(self.candidates[arm][arm])])
            if self.options.phasewait_no_order:
                y = x
            # AUTHOR_EXPERIMENT: inventory subtracts demand from old x, while
            # reward uses y.  Preserved here solely for experimental parity.
            if self.options.phasewait_inventory_correct or self.options.phasewait_no_order:
                x = y - self.demand[start_t]
            else:
                x -= self.demand[start_t]
            reward = -abs(y - self.demand[start_t])
            x = max(x, 0)
            total += reward
            self._append_day(start_t, arm, block_phase, 'phase_alignment', before, y, x, reward)
            start_t += 1
        t = start_t
        if t >= horizon - 1:
            return t, total, self.grid[self.candidates[arm][arm][-1]], x, q.copy(), v.copy(), False
        for episode in range(2 ** block_phase):
            actual_episode_start = t
            episode_reward = 0
            for _ in range(h):
                if t >= horizon - 1:
                    break
                before = x
                cap = self.grid[max(self.candidates[arm][t % h])]
                y = x if x > cap else cap
                x = y - self.demand[t]
                reward = -abs(x)
                x = max(x, 0)
                total += reward
                self._append_day(t, arm, block_phase, 'run', before, y, x, reward)
                episode_reward += reward
                t += 1
            self.arm_history[arm].append(episode_reward)
            update_start = actual_episode_start if self.options.actual_episode_start else start_t
            self._update_event('before', arm, block_phase, episode, update_start, q, v, live)
            q, v, valid = self._learn(arm, episode, block_phase, update_start, q, v)
            self._update_event('after', arm, block_phase, episode, update_start, q, v, live, valid)
            if not valid:
                return t, total, self.grid[self.candidates[arm][arm][-1]], x, q.copy(), v.copy(), False
            for other in live:
                matched = min(len(self.arm_history[arm]), len(self.arm_history[other]))
                if len(self.arm_history[other]) and len(live) >= 2:
                    advantage = (np.mean(self.arm_history[other][:matched]) -
                                 np.mean(self.arm_history[arm][:matched]))
                    if advantage > 2 * np.sqrt((h ** 4) / matched):
                        return t, total, self.grid[self.candidates[arm][arm][-1]], x, q.copy(), v.copy(), False
        return t, total, self.grid[self.candidates[arm][arm][-1]], x, q.copy(), v.copy(), True

    def _driver(self, break_on_equal, number):
        for phase in range(math.ceil(math.log(self.spec.T, 2))):
            # Source reassignment of W does not change an existing list iterator.
            for arm in list(self.live):
                callers_live = self.live
                before_t, before_x, before_threshold = self.clock, self.inventory, float(self.thresholds[arm])
                before_cost_count = len(self.cost_list)
                self._call_event('before', arm, phase, self.clock, self.inventory,
                                 self.thresholds[arm], callers_live,
                                 self.q_tables[arm], self.v_tables[arm], driver=number)
                result = self._block(arm, callers_live, phase, self.clock,
                                     np.copy(self.thresholds[arm]), self.inventory,
                                     self.q_tables[arm], self.v_tables[arm])
                self.clock, total, threshold, self.inventory, q, v, valid = result
                self.thresholds[arm] = threshold
                self._call_event('after', arm, phase, before_t, before_x,
                                 before_threshold, callers_live, q, v,
                                 returned=result, driver=number, costs_recorded=before_cost_count)
                if self.clock > self.spec.T or (break_on_equal and self.clock == self.spec.T):
                    break
                self.q_tables[arm], self.v_tables[arm] = q.copy(), v.copy()
                self.hql_cost += total
                if not valid:
                    self.live = [w for w in self.live if w != arm]

    def run(self):
        initial = self._global_state()
        if self.spec.dataset == 'rossmann' and not self.advice:
            self._driver(False, 0)
            self._driver(True, 1)
        else:
            self._driver(self.spec.dataset == 'synthetic', 0)
        trace = pd.DataFrame(self.daily)
        final = self._global_state()
        return dict(trace=trace, events=self.events, scheduler_events=self.scheduler_events,
                    init=initial, initial=initial,
                    final=final, demand=self.demand[:self.spec.T].copy(),
                    source_demand=self.demand.copy(), costs=-np.asarray(self.cost_list),
                    metadata=dict(profile=self.spec.profile if not any(asdict(self.options).values()) else 'DECLARED_POST_PARITY_VARIANT',
                                  options=asdict(self.options), dataset=self.spec.dataset,
                                  advice=self.advice, H=self.spec.H, T=self.spec.T,
                                  actions=len(self.grid), first_alpha=self.spec.alpha(0),
                                  total_cost=float(-sum(self.cost_list)),
                                  mean_cost=float(-np.mean(self.cost_list)),
                                  grid_sha256=_array_hash(self.grid),
                                  demand_sha256=_array_hash(self.demand[:self.spec.T])))

    def _global_state(self):
        state = dict(Q={w: q.copy() for w, q in self.q_tables.items()},
                     V={w: v.copy() for w, v in self.v_tables.items()},
                     A=deepcopy(self.candidates), W=list(self.live),
                     arm_cost=deepcopy(self.arm_history), start_t=self.clock,
                     start_x=float(self.inventory), start_threshold=self.thresholds.copy(),
                     cost_list=list(self.cost_list), hql_cost=float(self.hql_cost))
        if self.snapshots:
            return state
        for key in ('Q', 'V'):
            state[key] = {w: _array_hash(array) for w, array in state[key].items()}
        for key in ('A', 'arm_cost', 'W'):
            state[f'{key}_sha256'] = _json_hash(state.pop(key))
        state['start_threshold'] = state['start_threshold'].tolist()
        return state


def run_author_convention(dataset, seed=0, frame=None, demand=None, advice=False,
                          capture_states=True, snapshots=None, options=None):
    """Run an independently coded AUTHOR_EXPERIMENT profile.

    ``frame`` for Rossmann is the already preprocessed chronological Store-2
    frame.  Supply source ``demand`` directly for oracle comparisons if desired.
    Events record every before/after update, plus every scheduler call boundary.
    Hashes are always retained; complete snapshots are optional for larger runs.
    """
    if options is None:
        options = ExperimentOptions()
    elif isinstance(options, dict):
        options = ExperimentOptions(**options)
    if dataset == 'synthetic':
        offset = 1 if options.synthetic_alpha_first_one else 0
        spec = AuthorConvention('synthetic', 5, 5000, 15, 1 / 10, offset, 1.)
        if demand is None:
            demand = synthetic_source_demands(seed, spec.T)
    elif dataset in ('rossmann', 'rossman'):
        if demand is None:
            if frame is None:
                raise ValueError('A preprocessed Rossmann frame or demand array is required')
            demand = rossmann_source_demands(frame)
        spec = AuthorConvention('rossmann', 7, len(demand), 500, 1, 1, .5)
    else:
        raise ValueError('dataset must be synthetic or rossmann')
    keep = capture_states if snapshots is None else snapshots
    return AuthorConventionExperiment(spec, demand, advice=advice, snapshots=keep, options=options).run()
