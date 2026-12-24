#pragma once
#include <cstdio>
#include <string>

inline int g_pass = 0, g_fail = 0;
#define CHECK(cond) do { if (cond) { ++g_pass; } else { ++g_fail; \
    std::fprintf(stderr, "FAIL %s:%d: %s\n", __FILE__, __LINE__, #cond); } } while (0)
#define CHECK_EQ_STR(a, b) do { const std::string a_(a), b_(b); if (a_ == b_) { ++g_pass; } else { ++g_fail; \
    std::fprintf(stderr, "FAIL %s:%d: '%s' != '%s'\n", __FILE__, __LINE__, a_.c_str(), b_.c_str()); } } while (0)

void testNames();
void testColonyNames();
void testShortNames();
void testLiveRank();
void testCodeWriter();
void testRulerDynasty();
void testGameBinary();
