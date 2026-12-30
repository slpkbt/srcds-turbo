#pragma once
// Look up the public factory in an already loaded Source module.
// The caller never owns engine objects and may use them only on the game thread.
#include <cstring>
#ifdef _WIN32
#include <windows.h>
#else
#include <dlfcn.h>
#include <link.h>
#endif

namespace direct {
using Factory = void* (*)(const char*, int*);
inline Factory factory(const char* module) {
#ifdef _WIN32
    auto loaded = GetModuleHandleA(module);
    return loaded ? reinterpret_cast<Factory>(GetProcAddress(loaded, "CreateInterface")) : nullptr;
#else
    struct Request { const char* name; Factory entry; } req{module, nullptr};
    dl_iterate_phdr([](dl_phdr_info* info, size_t, void* context) {
        auto& request = *static_cast<Request*>(context);
        const auto path = info->dlpi_name;
        const auto sep = std::strrchr(path, '/');
        if (std::strcmp(sep ? sep + 1 : path, request.name)) return 0;
        void* lib = dlopen(path, RTLD_NOLOAD | RTLD_LAZY);
        if (lib) {
            request.entry = reinterpret_cast<Factory>(dlsym(lib, "CreateInterface"));
            dlclose(lib);
        }
        return 1;
    }, &req);
    return req.entry;
#endif
}
template<class T> T* acquire(Factory f, const char* version) {
    int status = 1;
    if (!f) return nullptr;
    auto ptr = f(version, &status);
    return status == 0 ? static_cast<T*>(ptr) : nullptr;
}
#ifdef _WIN32
inline constexpr char engineName[] = "engine.dll", gameName[] = "server.dll", physicsName[] = "vphysics.dll";
#else
inline constexpr char engineName[] = "engine.so", gameName[] = "server.so", physicsName[] = "vphysics.so";
#endif
} // namespace direct
