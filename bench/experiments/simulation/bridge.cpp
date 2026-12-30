// Offline Linux trial. The two APIs share a VM, each owns its own bindings.
#define gmod13_open open_runtime
#define gmod13_close close_runtime
#include "../../../native/module.cpp"
#undef gmod13_open
#undef gmod13_close

extern "C" int open_post(State);
extern "C" int close_post(State);

MODULE_API int gmod13_open(State L) {
    open_runtime(L);
    if (owner == L) open_post(L);
    return 0;
}

MODULE_API int gmod13_close(State L) {
    close_post(L);
    return close_runtime(L);
}
