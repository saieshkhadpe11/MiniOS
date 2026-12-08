#ifndef MINIOS_SCHEDULER_H
#define MINIOS_SCHEDULER_H

#include <cstdint>
#include <vector>

namespace minios {

using Time = std::int64_t;

enum class Algorithm { Fcfs, Sjf, RoundRobin, Priority, Srtf, PreemptivePriority };

struct Process {
    int pid;
    int arrival;
    int burst;
    int priority;
};

struct ProcessMetrics {
    Time completion;
    Time waiting;
    Time turnaround;
    Time response;
};

struct Interval {
    Time start;
    Time end;
    int pid;  // Zero denotes idle CPU time.
};

struct Result {
    std::vector<ProcessMetrics> processes;  // Matches the input order.
    std::vector<Interval> timeline;
    Time elapsed = 0;
    Time busy = 0;
    Time context_switches = 0;
    double cpu_utilization = 0;  // Percent.
    double throughput = 0;       // Completed processes per time unit.
};

// Throws std::invalid_argument for an invalid workload or scheduling option.
Result simulate(const std::vector<Process>& processes, Algorithm algorithm, int quantum = 0);

}  // namespace minios

#endif
