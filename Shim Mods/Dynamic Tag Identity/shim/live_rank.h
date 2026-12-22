#pragma once
#include "engine_api.h"
#include <mutex>

namespace dynname {
// The rank field of a live country, held for as long as we evaluate its
// conditions. EU5 conditions are written for EU5's tiers, so a virtual rank
// stands in the field meanwhile. Names and flags do this on different threads:
// one lock keeps a virtual rank from being read, or written back, as the real
// one. It is the innermost resolver lock (names or flags -> LiveRank -> data).
class LiveRank {
public:
    explicit LiveRank(void* country)
        : lock_(mutex()), field_(*reinterpret_cast<int*>(static_cast<char*>(country) + OFF_COUNTRY_RANK)),
          actual_(field_) {}
    ~LiveRank() { set(actual_); }
    LiveRank(const LiveRank&) = delete;
    LiveRank& operator=(const LiveRank&) = delete;
    int actual() const { return actual_; }
    void set(int rank) { if (field_ != rank) field_ = rank; }
private:
    static std::mutex& mutex() { static std::mutex m; return m; }
    std::lock_guard<std::mutex> lock_;
    int& field_;
    const int actual_;
};
} // namespace dynname
