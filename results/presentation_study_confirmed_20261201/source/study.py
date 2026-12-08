"""Post-parity experiments; AUTHOR_EXPERIMENT itself is left untouched.

The declared study profile fixes physical inventory on alignment days, guards
learning observations, and completes the same real-day budget for every policy.
It preserves the experimental update conventions; it is not a certification of
the theoretical algorithm. Original supplementary inputs are not distributed.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass
import hashlib
import json
import math
import time

import numpy as np
import pandas as pd

try:
    from .author_engine import AuthorConvention, AuthorConventionExperiment, ExperimentOptions
except ImportError:
    from author_engine import AuthorConvention, AuthorConventionExperiment, ExperimentOptions


@dataclass(frozen=True)
class StudyConfig:
    name: str
    model: str = "source"
    amplitude: float = 1.0
    declared_period: int = 5
    waiting: str = "no_order"
    fixed_arm: int | None = None
    confidence_multiplier: float = 1.0
    days: int = 5000


def configurations():
    rows = [StudyConfig("meta_phase_replenish", waiting="replenish"),
            StudyConfig("meta_no_order")]
    rows += [StudyConfig(f"fixed_arm_{w}", fixed_arm=w) for w in range(5)]
    rows += [StudyConfig(f"declared_{h}", declared_period=h) for h in (1, 4, 6, 10)]
    for amplitude in (0.0, 0.5, 1.0):
        for h in (1, 5):
            rows.append(StudyConfig(f"cyclic_a{amplitude:g}_h{h}", model="balanced",
                                    amplitude=amplitude, declared_period=h))
    rows += [StudyConfig(f"confidence_{c:g}", confidence_multiplier=c) for c in (0.5, 2.0)]
    return rows


def support(model="source", amplitude=1.0):
    means = np.array([9., 4., 1., 0., 6.]) if model == "source" else (
        6. + amplitude * np.array([5., 0., -3., -4., 2.]))
    # Integer tenths prevent accidental changes to the distribution by rounding.
    return np.maximum(np.rint(means[:, None] * 10).astype(int) + np.arange(-10, 11), 0)


def demand_path(seed, days=5000, model="source", amplitude=1.0):
    rng = np.random.RandomState(int(seed))
    noise = rng.randint(-10, 11, size=days) / 10.
    means = np.array([9., 4., 1., 0., 6.]) if model == "source" else (
        6. + amplitude * np.array([5., 0., -3., -4., 2.]))
    return np.maximum(means[np.arange(days) % len(means)] + noise, 0.)


class SalesOnly:
    """Expose only a completed day's censored sale to the learning routine."""
    def __init__(self, sales):
        self.values = sales

    def __getitem__(self, index):
        if not isinstance(index, (int, np.integer)) or not 0 <= index < len(self.values):
            raise AssertionError(f"Learner requested unavailable day {index}; observed {len(self.values)}")
        return self.values[index]


class PhysicalStudy(AuthorConventionExperiment):
    def __init__(self, config, demand, *, sales_only=True, fast=True):
        if config.waiting not in ("replenish", "no_order"):
            raise ValueError(config.waiting)
        spec = AuthorConvention("synthetic", config.declared_period, config.days,
                                15, .1, 0, config.confidence_multiplier,
                                profile="POST_PARITY_PHYSICAL")
        options = ExperimentOptions(phasewait_inventory_correct=True,
                                    phasewait_no_order=config.waiting == "no_order")
        super().__init__(spec, demand, snapshots=False, options=options)
        self.config, self.sales_only, self.fast = config, sales_only, fast
        if config.fixed_arm is not None:
            self.live = [config.fixed_arm]
        self.update_calls = 0
        self.call_count = 0
        self.update_seconds = 0.
        self.block_seconds = 0.
        self._entry = 15.
        self.sales = []

    def _closest_index(self, stock):
        if not self.fast:
            return super()._closest_index(stock)
        if stock <= 0:
            return 0
        # Same distances and first-minimum tie rule as the supplied Python loop.
        return int(np.argmin(np.abs(np.where(self.grid < stock, 0., self.grid) - stock)))

    def _update_event(self, when, *args, **kwargs):
        if when == "before":
            self.update_calls += 1

    def _call_event(self, when, arm, phase, start_t, start_x, start_threshold, *args, **kwargs):
        if when == "before":
            self.call_count += 1
            self._entry = float(start_threshold)

    def _learn(self, *args):
        started = time.perf_counter()
        original = self.demand
        try:
            if self.sales_only:
                self.demand = SalesOnly(self.sales)
            return super()._learn(*args)
        finally:
            self.demand = original
            self.update_seconds += time.perf_counter() - started

    def _block(self, *args):
        started = time.perf_counter()
        try:
            return self._physical_block(*args)
        finally:
            self.block_seconds += time.perf_counter() - started

    def _physical_block(self, arm, live, block_phase, start_t, entry_threshold, start_x, q, v):
        """Source update rules with a strict real-day/complete-episode boundary.

        Unlike the supplementary driver, never learn again after the clock
        stops and never count an empty or partial episode as new HQL data.
        """
        h, horizon = self.spec.H, self.spec.T
        x, total = start_x, 0.
        def answer(t, valid=True):
            return t, total, self.grid[self.candidates[arm][arm][-1]], x, q.copy(), v.copy(), valid
        while x > entry_threshold and start_t < horizon:
            before, y = x, x
            x = max(y-self.demand[start_t],0.)
            reward = -abs(y-self.demand[start_t]); total += reward
            self._append_day(start_t,arm,block_phase,"drain_wait",before,y,x,reward)
            start_t += 1
        while start_t < horizon and start_t % h != arm % h:
            before = x
            y = x if self.options.phasewait_no_order else max(x,self.grid[max(self.candidates[arm][arm])])
            x = max(y-self.demand[start_t],0.)
            reward = -abs(y-self.demand[start_t]); total += reward
            self._append_day(start_t,arm,block_phase,"phase_alignment",before,y,x,reward)
            start_t += 1
        t = start_t
        for episode in range(2**block_phase):
            if t >= horizon:
                return answer(t)
            actual_start, episode_reward = t, 0.
            for _ in range(h):
                if t >= horizon:
                    break
                before = x
                cap = self.grid[max(self.candidates[arm][t % h])]
                y = max(x,cap)
                x = max(y-self.demand[t],0.)
                reward = -abs(y-self.demand[t]); total += reward
                self._append_day(t,arm,block_phase,"run",before,y,x,reward)
                # Meta must obey censored feedback as well as the base learner.
                # Observable reward equals -true_cost+demand in these units.
                episode_reward += self.sales[-1]-x
                t += 1
            if t-actual_start < h:
                return answer(t)
            self.arm_history[arm].append(episode_reward)
            update_start = actual_start if self.options.actual_episode_start else start_t
            self._update_event("before",arm,block_phase,episode,update_start,q,v,live)
            q,v,valid = self._learn(arm,episode,block_phase,update_start,q,v)
            self._update_event("after",arm,block_phase,episode,update_start,q,v,live,valid)
            if not valid:
                return answer(t,False)
            for other in live:
                matched = min(len(self.arm_history[arm]),len(self.arm_history[other]))
                if len(self.arm_history[other]) and len(live) >= 2:
                    advantage = np.mean(self.arm_history[other][:matched])-np.mean(self.arm_history[arm][:matched])
                    if advantage > 2*np.sqrt(h**4/matched):
                        return answer(t,False)
        return answer(t)

    def _driver(self, break_on_equal=True, number=0):
        for phase in range(math.ceil(math.log(self.spec.T,2))):
            for arm in list(self.live):
                if self.clock >= self.spec.T:
                    return
                self._call_event("before",arm,phase,self.clock,self.inventory,self.thresholds[arm])
                result = self._block(arm,self.live,phase,self.clock,self.thresholds[arm],
                                     self.inventory,self.q_tables[arm],self.v_tables[arm])
                self.clock,total,threshold,self.inventory,q,v,valid = result
                self.thresholds[arm] = threshold
                self.q_tables[arm],self.v_tables[arm] = q.copy(),v.copy()
                self.hql_cost += total
                if not valid:
                    self.live = [w for w in self.live if w != arm]
            if not self.live:
                return

    def _append_day(self, t, arm, block_phase, stage, opening, target, after, reward):
        if self.daily and t != self.daily[-1]["day"]:
            raise AssertionError("Real-day clock skipped or repeated a day")
        super()._append_day(t, arm, block_phase, stage, opening, target, after, reward)
        self.sales.append(min(float(target), float(self.demand[t])))
        waiting = stage in ("drain_wait", "phase_alignment")
        self.daily[-1].update(
            waiting=waiting,
            wrong_phase=bool(waiting and t % self.spec.H != arm),
            excess_stock=bool(waiting and opening > self._entry),
            entry_threshold=float(self._entry))

    def run(self):
        started = time.perf_counter()
        self._driver(True, 0)
        # A deliberately fixed copy can retire. Retain it as an explicit
        # diagnostic policy-plus-no-order-fallback; never present it as a viable
        # standalone HQL comparator or omit its unfavorable seeds.
        missing = self.spec.T - len(self.daily)
        fallback_reason = "terminal_completion" if missing <= 1 else "no_live_arm_fallback"
        last_arm = self.daily[-1]["arm"] if self.daily else 0
        for t in range(len(self.daily), self.spec.T):
            y = self.inventory
            after = max(y - self.demand[t], 0)
            self._append_day(t, last_arm, -1, fallback_reason, y, y, after, -abs(y-self.demand[t]))
            self.inventory = after
        trace = pd.DataFrame(self.daily)
        self.clock = self.spec.T
        checks = check_physics(trace, self.demand, self.grid[-1])
        wait = trace.waiting.to_numpy(bool)
        stage = trace.stage.to_numpy()
        actual_switches = int(np.count_nonzero(np.diff(trace.arm.to_numpy())))
        metrics = dict(
            config=self.config.name, profile="POST_PARITY_PHYSICAL",
            model=self.config.model, amplitude=self.config.amplitude,
            declared_period=self.spec.H, true_period=5,
            days=len(trace), mean_cost=float(trace.recorded_cost.mean()),
            total_cost=float(trace.recorded_cost.sum()),
            waiting_days=int(wait.sum()),
            drain_stage_days=int(np.count_nonzero(stage == "drain_wait")),
            phase_stage_days=int(np.count_nonzero(stage == "phase_alignment")),
            wrong_phase_wait_days=int(trace.wrong_phase.sum()),
            excess_stock_wait_days=int(trace.excess_stock.sum()),
            overlap_wait_days=int((trace.wrong_phase & trace.excess_stock).sum()),
            cost_during_wait=float(trace.loc[wait, "recorded_cost"].sum()),
            switches=actual_switches, block_calls=self.call_count,
            update_calls=self.update_calls, live_arms_at_end=len(self.live),
            retirement_fallback=bool(missing > 1),
            terminal_completion_days=int(np.count_nonzero(stage == "terminal_completion")),
            fallback_days=int(np.count_nonzero(stage == "no_live_arm_fallback")),
            kernel_seconds=time.perf_counter()-started,
            update_seconds=self.update_seconds,
            physical_checks_passed=checks,
            demand_sha256=hashlib.sha256(np.asarray(self.demand, dtype="<f8").tobytes()).hexdigest(),
        )
        assert self.update_calls <= self.spec.T // self.spec.H
        return dict(trace=trace, metrics=metrics,
                    Q=self.q_tables, V=self.v_tables, A=self.candidates,
                    history=self.arm_history, live=self.live)


def check_physics(trace, demand, capacity):
    np.testing.assert_array_equal(trace.day, np.arange(1, len(demand)+1))
    x, y = trace.opening.to_numpy(), trace.target.to_numpy()
    d = np.asarray(demand)
    after = np.maximum(y-d, 0.)
    assert np.all(y >= x-1e-12) and np.all(y <= capacity+1e-12)
    np.testing.assert_allclose(x[1:], after[:-1], rtol=0, atol=1e-12)
    np.testing.assert_allclose(trace.code_inventory_after, after, rtol=0, atol=1e-12)
    np.testing.assert_allclose(trace.recorded_cost, np.abs(y-d), rtol=0, atol=1e-12)
    return True


def exact_dp(support_tenths, days, cap_tenths=149):
    """Known-distribution finite-horizon DP; stock, demand in integer tenths.

    Unit holding/shortage costs, no disposal, no ordering cost, terminal value 0.
    This is independent of the supplementary DP's sample-aggregation code.
    """
    atoms = np.asarray(support_tenths, dtype=int)
    levels = np.arange(cap_tenths+1)
    next_x = np.maximum(levels[None, :, None]-atoms[:, None, :], 0)
    stage = np.abs(levels[None, :, None]-atoms[:, None, :]) / 10.
    policy = np.empty((days, len(levels)), dtype=np.int16)
    value = np.zeros(len(levels))
    for t in range(days-1, -1, -1):
        h = t % len(atoms)
        q = (stage[h] + value[next_x[h]]).mean(axis=1)
        # Suffix minima impose y>=x; '<=' selects the smaller action on ties.
        best = len(levels)-1
        for x in range(len(levels)-1, -1, -1):
            if q[x] <= q[best]:
                best = x
            policy[t, x] = best
        value = q[policy[t]]
    return policy, float(value[0])


def best_constant(support_tenths, cap_tenths=149):
    levels = np.arange(cap_tenths+1)
    cost = np.abs(levels[:, None, None]-np.asarray(support_tenths)[None, :, :]).mean(axis=(1, 2))
    target = int(np.argmin(cost))
    return target, float(cost[target]/10.)


def evaluate_known_policy(demand, *, policy=None, constant=None):
    demand_units = np.rint(np.asarray(demand)*10).astype(int)
    x = 0
    costs, targets = [], []
    for t, d in enumerate(demand_units):
        y = max(x, constant) if constant is not None else int(policy[t, x])
        assert y >= x
        targets.append(y/10.)
        costs.append(abs(y-d)/10.)
        x = max(y-d, 0)
    return np.asarray(costs), np.asarray(targets)


def configuration_hash(config):
    return hashlib.sha256(json.dumps(asdict(config), sort_keys=True).encode()).hexdigest()
