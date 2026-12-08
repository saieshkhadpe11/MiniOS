#include "scheduler.h"

#include <iomanip>
#include <iostream>
#include <limits>
#include <locale>
#include <sstream>
#include <stdexcept>
#include <string>

namespace {

using minios::Algorithm;
using minios::Process;
using minios::Result;

Algorithm parse_algorithm(const std::string& name) {
    if (name == "fcfs") return Algorithm::Fcfs;
    if (name == "sjf") return Algorithm::Sjf;
    if (name == "rr") return Algorithm::RoundRobin;
    if (name == "priority") return Algorithm::Priority;
    if (name == "srtf") return Algorithm::Srtf;
    if (name == "preemptive-priority") return Algorithm::PreemptivePriority;
    throw std::invalid_argument("unknown algorithm");
}

int parse_integer(const std::string& token) {
    std::size_t consumed = 0;
    const long long value = std::stoll(token, &consumed, 10);
    if (consumed != token.size() || value < std::numeric_limits<int>::min() ||
        value > std::numeric_limits<int>::max()) {
        throw std::invalid_argument("expected a 32-bit integer");
    }
    return static_cast<int>(value);
}

std::vector<Process> read_processes(std::istream& input) {
    std::vector<Process> processes;
    std::string line;
    std::size_t line_number = 0;
    while (std::getline(input, line)) {
        ++line_number;
        std::istringstream row(line);
        std::string pid, arrival, burst, priority, extra;
        if (!(row >> pid)) {
            continue;
        }
        try {
            if (!(row >> arrival >> burst >> priority) || (row >> extra)) {
                throw std::invalid_argument("expected PID, arrival, burst, and priority");
            }
            processes.push_back({parse_integer(pid), parse_integer(arrival),
                                 parse_integer(burst), parse_integer(priority)});
        } catch (const std::logic_error& error) {
            throw std::invalid_argument("line " + std::to_string(line_number) + ": " + error.what());
        }
    }
    if (input.bad() || !input.eof()) {
        throw std::runtime_error("failed to read process input");
    }
    return processes;
}

void write_json(const std::string& algorithm, int quantum,
                const std::vector<Process>& processes, const Result& result) {
    std::cout.imbue(std::locale::classic());
    std::cout << std::setprecision(std::numeric_limits<double>::max_digits10)
              << "{\n  \"algorithm\": \"" << algorithm << "\",\n";
    if (quantum > 0) {
        std::cout << "  \"quantum\": " << quantum << ",\n";
    }
    std::cout << "  \"elapsed_time\": " << result.elapsed
              << ",\n  \"busy_time\": " << result.busy
              << ",\n  \"idle_time\": " << result.elapsed - result.busy
              << ",\n  \"cpu_utilization\": " << result.cpu_utilization
              << ",\n  \"throughput\": " << result.throughput
              << ",\n  \"context_switches\": " << result.context_switches
              << ",\n  \"processes\": [\n";
    for (std::size_t i = 0; i < processes.size(); ++i) {
        const Process& process = processes[i];
        const auto& metrics = result.processes[i];
        if (i > 0) std::cout << ",\n";
        std::cout << "    {\"pid\": " << process.pid
                  << ", \"arrival\": " << process.arrival
                  << ", \"burst\": " << process.burst
                  << ", \"priority\": " << process.priority
                  << ", \"completion\": " << metrics.completion
                  << ", \"waiting\": " << metrics.waiting
                  << ", \"turnaround\": " << metrics.turnaround
                  << ", \"response\": " << metrics.response << '}';
    }
    std::cout << "\n  ],\n  \"timeline\": [\n";
    bool first = true;
    for (const auto& interval : result.timeline) {
        if (!first) std::cout << ",\n";
        first = false;
        std::cout << "    {\"start\": " << interval.start << ", \"end\": " << interval.end
                  << ", \"pid\": ";
        if (interval.pid == 0) std::cout << "null";
        else std::cout << interval.pid;
        std::cout << '}';
    }
    std::cout << "\n  ]\n}\n";
}

void usage(std::ostream& output) {
    output << "Usage: minios <fcfs|sjf|rr|priority|srtf|preemptive-priority> [quantum]\n"
           << "Supply one process per stdin line: PID arrival burst priority.\n";
}

}  // namespace

int main(int argc, char* argv[]) {
    if (argc == 2 && std::string(argv[1]) == "--help") {
        usage(std::cout);
        return 0;
    }
    try {
        if (argc < 2 || argc > 3) {
            throw std::invalid_argument("incorrect number of arguments");
        }
        const std::string name = argv[1];
        const Algorithm algorithm = parse_algorithm(name);
        const bool round_robin = algorithm == Algorithm::RoundRobin;
        if (round_robin != (argc == 3)) {
            throw std::invalid_argument("only Round Robin requires a quantum argument");
        }
        const int quantum = round_robin ? parse_integer(argv[2]) : 0;
        if (round_robin && quantum <= 0) {
            throw std::invalid_argument("quantum must be positive");
        }
        const auto processes = read_processes(std::cin);
        const auto result = minios::simulate(processes, algorithm, quantum);
        write_json(name, quantum, processes, result);
        return 0;
    } catch (const std::exception& error) {
        std::cerr << "Error: " << error.what() << '\n';
        return 1;
    }
}
