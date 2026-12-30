#pragma once
#include "islands.hpp"
#include <array>
#include <cstdint>
namespace recorded {
using namespace island;
constexpr int samples=96, capacity=192;
struct StateData {
    Body state;
    V3 rot{},implicit{},local{},offset{},omega{},atOrigin{},worldOmega{};
    float damping=0,spinDamping=0,mass=0,drag=0;
    int external=0,points=0,constraints=0,hasDrag=0;
};
struct Slice {
    int step=0,n=0,fixtureCount=0,points=0;
    float dt=0,time=0,density=0;
    std::array<StateData,capacity> data{};
    std::array<std::bitset<capacity>,capacity> neighbors{};
    bool touch(int i,int j) const {
        return neighbors[std::min(i,j)].test(std::max(i,j));
    }
};
struct Recording {
    std::uint32_t magic=0x53495432;
    int frames=0;
    std::array<Slice,samples> history{};
};
static_assert(std::is_trivially_copyable_v<Recording>);
}
