// Research build, linked with spatial.cpp in a separate translation unit.
// The existing Lua API remains available even if Source factories are absent.
#define gmod13_open open_runtime
#define gmod13_close close_runtime
#include "../../../native/module.cpp"
#undef gmod13_open
#undef gmod13_close

extern "C" int open_spatial(State);
extern "C" int close_spatial(State);

MODULE_API int gmod13_open(State L) {
    open_runtime(L);
    if (owner==L) open_spatial(L);
    return 0;
}
MODULE_API int gmod13_close(State L) {
    close_spatial(L);
    return close_runtime(L);
}
