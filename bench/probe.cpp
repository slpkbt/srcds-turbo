/*
 * Read-only, dependency-free probe for the benchmark. Every server flavour
 * receives this same module. One snapshot per GM:Tick, no detours.
 */
#ifdef _WIN32
#define WIN32_LEAN_AND_MEAN
#include <windows.h>
#define API extern "C" __declspec(dllexport)
#else
#include <dlfcn.h>
#include <time.h>
#define API extern "C" __attribute__((visibility("default")))
#endif

namespace {
using Callback = int (*)(void*);
using PushNumber = void (*)(void*, double);
using PushClosure = void (*)(void*, Callback, int);
using SetField = void (*)(void*, int, const char*);

PushNumber pushNumber{};
#ifdef _WIN32
double seconds(const FILETIME& x) {
    return ((static_cast<unsigned long long>(x.dwHighDateTime) << 32) | x.dwLowDateTime) * 1e-7;
}
#endif

int sample(void* L) {
    double cpu = -1, cycles = -1;
#ifdef _WIN32
    const HANDLE thread = GetCurrentThread();
    FILETIME birth{}, end{}, kernel{}, user{};
    ULONG64 count{};
    if (GetThreadTimes(thread, &birth, &end, &kernel, &user))
        cpu = seconds(kernel) + seconds(user);
    // Keep cycles in their native units. Clock frequency can vary.
    if (QueryThreadCycleTime(thread, &count))
        cycles = static_cast<double>(count);
#else
    timespec time{};
    if (clock_gettime(CLOCK_THREAD_CPUTIME_ID, &time) == 0)
        cpu = time.tv_sec + time.tv_nsec * 1e-9;
#endif
    pushNumber(L, cpu);
    pushNumber(L, cycles);
    return 2;
}
} // namespace

API int gmod13_open(void* L) {
#ifdef _WIN32
    const auto lib = GetModuleHandleW(L"lua_shared.dll");
    if (!lib) return 0;
    pushNumber = reinterpret_cast<PushNumber>(GetProcAddress(lib, "lua_pushnumber"));
    auto pushClosure = reinterpret_cast<PushClosure>(GetProcAddress(lib, "lua_pushcclosure"));
    auto setField = reinterpret_cast<SetField>(GetProcAddress(lib, "lua_setfield"));
#else
    auto lib = dlopen("lua_shared.so", RTLD_LAZY | RTLD_NOLOAD);
    auto lookup = [lib](const char* name) { return dlsym(lib ? lib : RTLD_DEFAULT, name); };
    pushNumber = reinterpret_cast<PushNumber>(lookup("lua_pushnumber"));
    auto pushClosure = reinterpret_cast<PushClosure>(lookup("lua_pushcclosure"));
    auto setField = reinterpret_cast<SetField>(lookup("lua_setfield"));
    if (lib) dlclose(lib);
#endif
    if (!pushNumber || !pushClosure || !setField) return 0;
    pushClosure(L, sample, 0);
    setField(L, -10002, "SSTBenchmarkSample"); // LUA_GLOBALSINDEX in Lua 5.1
    return 0;
}
API int gmod13_close(void*) { return 0; }
