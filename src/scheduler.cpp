#include "scheduler.h"

#include <algorithm>
#include <numeric>
#include <set>
#include <stdexcept>
#include <tuple>

namespace minios {
namespace {

struct ProcessState {
    Time remaining = 0;
    Time first_start = -1;
};

void append_interval(Result& result, Time start, Time end, int pid) {
    if (!result.timeline.empty()) {
        Interval& previous = result.timeline.back();
        if (previous.pid == pid) {
            previous.end = end;
            return;
        }
        if (previous.pid != 0 && pid != 0) {
            ++result.context_switches;
        }
    }
    result.timeline.push_back({start, end, pid});
}

}  // namespace

Result simulate(const std::vector<Process>& processes, Algorithm algorithm, int quantum) {
    switch (algorithm) {
        case Algorithm::Fcfs:
        case Algorithm::Sjf:
        case Algorithm::RoundRobin:
        case Algorithm::Priority:
        case Algorithm::Srtf:
        case Algorithm::PreemptivePriority:
            break;
        default:
            throw std::invalid_argument("unknown scheduling algorithm");
    }
    const bool round_robin = algorithm == Algorithm::RoundRobin;
    const bool preemptive = algorithm == Algorithm::Srtf ||
                            algorithm == Algorithm::PreemptivePriority;
    if (round_robin ? quantum <= 0 : quantum != 0) {
        throw std::invalid_argument("a positive quantum is required only for Round Robin");
    }
    if (processes.empty()) {
        throw std::invalid_argument("at least one process is required");
    }

    Result result;
    result.processes.resize(processes.size());
    std::vector<ProcessState> states(processes.size());
    std::set<int> pids;
    for (std::size_t i = 0; i < processes.size(); ++i) {
        const Process& process = processes[i];
        if (process.pid <= 0 || process.arrival < 0 || process.burst <= 0) {
            throw std::invalid_argument("PID and burst must be positive and arrival must be nonnegative");
        }
        if (!pids.insert(process.pid).second) {
            throw std::invalid_argument("duplicate PID");
        }
        states[i].remaining = process.burst;
        result.busy += process.burst;
    }

    std::vector<std::size_t> arrivals(processes.size());
    std::iota(arrivals.begin(), arrivals.end(), std::size_t{0});
    std::stable_sort(arrivals.begin(), arrivals.end(), [&](std::size_t a, std::size_t b) {
        return processes[a].arrival < processes[b].arrival;
    });

    // Rank first, then queue order for RR or arrival order for the other policies.
    using ReadyEntry = std::tuple<Time, Time, std::size_t>;
    std::set<ReadyEntry> ready;
    Time queue_order = 0;
    const auto enqueue = [&](std::size_t arrival_order) {
        const std::size_t index = arrivals[arrival_order];
        Time rank = 0;
        if (algorithm == Algorithm::Sjf || algorithm == Algorithm::Srtf) {
            rank = states[index].remaining;
        } else if (algorithm == Algorithm::Priority || algorithm == Algorithm::PreemptivePriority) {
            rank = processes[index].priority;
        }
        ready.emplace(rank, round_robin ? queue_order++ : static_cast<Time>(arrival_order),
                      arrival_order);
    };

    Time now = 0;
    std::size_t next = 0;
    const auto admit_arrivals = [&]() {
        while (next < arrivals.size() && processes[arrivals[next]].arrival <= now) {
            enqueue(next++);
        }
    };

    admit_arrivals();
    while (next < arrivals.size() || !ready.empty()) {
        if (ready.empty()) {
            const Time arrival = processes[arrivals[next]].arrival;
            append_interval(result, now, arrival, 0);
            now = arrival;
            admit_arrivals();
        }

        const std::size_t order = std::get<2>(*ready.begin());
        ready.erase(ready.begin());
        const std::size_t index = arrivals[order];
        const Process& process = processes[index];
        ProcessState& state = states[index];
        if (state.first_start < 0) {
            state.first_start = now;
        }

        Time duration = state.remaining;
        if (preemptive && next < arrivals.size()) {
            duration = std::min(duration, processes[arrivals[next]].arrival - now);
        } else if (round_robin) {
            Time budget = quantum;
            if (ready.empty()) {
                // Skip uncontested quanta up to the first boundary at or after an arrival.
                budget = state.remaining;
                if (next < arrivals.size()) {
                    const Time until_arrival = processes[arrivals[next]].arrival - now;
                    budget = ((until_arrival + quantum - 1) / quantum) * quantum;
                }
            }
            duration = std::min(duration, budget);
        }

        append_interval(result, now, now + duration, process.pid);
        now += duration;
        state.remaining -= duration;
        admit_arrivals();

        if (state.remaining == 0) {
            const Time turnaround = now - process.arrival;
            result.processes[index] = {now, turnaround - process.burst, turnaround,
                                       state.first_start - process.arrival};
        } else {
            enqueue(order);
        }
    }

    result.elapsed = now;
    result.cpu_utilization = 100.0 * result.busy / now;
    result.throughput = static_cast<double>(processes.size()) / now;
    return result;
}

}  // namespace minios
