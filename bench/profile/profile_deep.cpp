/* Linux x86-64 research probe. Compile beside bench/probe.cpp.
 * Raw samples cover ONLY the calling thread. Never use as a timing control.
 * No signal handlers, kernel samples, privileged events or background thread. */
#ifndef _GNU_SOURCE
#define _GNU_SOURCE
#endif
#include <errno.h>
#include <fcntl.h>
#include <link.h>
#include <linux/perf_event.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/ioctl.h>
#include <sys/mman.h>
#include <sys/resource.h>
#include <sys/syscall.h>
#include <unistd.h>

#define gmod13_open neutral_open
#define gmod13_close neutral_close
#include "probe.cpp"
#undef gmod13_open
#undef gmod13_close

namespace sampler {
using u64 = uint64_t;
using ToNumber = double (*)(void*, int);
ToNumber number{};
struct Mark { u64 ns; unsigned id; };
struct Region { u64 start, stop, base; unsigned index; };
struct Trace {
    int fd{-1}, tid{};
    FILE* file{};
    perf_event_mmap_page* meta{};
    size_t bytes{};
    bool chains{};
    u64 period{}, start{}, cpu{};
    rusage usage{};
    unsigned markCount{}, missedMarks{}, regions{};
} data;
constexpr unsigned maxMarks=1048576, maxRegions=1024;
Mark marks[maxMarks];
Region regions[maxRegions];

u64 ns(clockid_t clock) {
    timespec t{};
    if (clock_gettime(clock,&t)) return 0;
    return u64(t.tv_sec)*1000000000u+t.tv_nsec;
}
u64 micros(timeval v) {return u64(v.tv_sec)*1000000u+v.tv_usec;}
int tid() {return int(syscall(SYS_gettid));}

void release() {
    if (data.fd>=0) {
        ioctl(data.fd,PERF_EVENT_IOC_DISABLE,0);
        close(data.fd);
    }
    if (data.meta) munmap(data.meta,data.bytes);
    if (data.file) fclose(data.file);
    data=Trace{};
}
int fail(void* L,int err) {
    release();
    pushNumber(L,-double(err ? err : EIO));
    return 1;
}
int begin(void* L) {
    const char* target=getenv("SST_PROFILE");
    if (!target || target[0]!='/') return fail(L,EINVAL);
    if (data.fd>=0) return fail(L,EBUSY);
    data.tid=tid();
    const char* rate=getenv("SST_PERIOD_NS");
    data.period=rate?strtoull(rate,nullptr,10):487319;
    if (data.period<100000 || data.period>100000000) return fail(L,ERANGE);
    data.chains=getenv("SST_LEAF_ONLY")==nullptr;
    perf_event_attr attr{};
    attr.type=PERF_TYPE_SOFTWARE;
    attr.size=PERF_ATTR_SIZE_VER5;
    attr.config=PERF_COUNT_SW_CPU_CLOCK;
    attr.sample_period=data.period;
    attr.sample_type=PERF_SAMPLE_IP|PERF_SAMPLE_TIME;
    if (data.chains) {
        attr.sample_type |= PERF_SAMPLE_CALLCHAIN;
        attr.sample_max_stack=64;
    }
    attr.exclude_kernel=1;
    attr.exclude_callchain_kernel=1;
    attr.exclude_hv=1;
    attr.disabled=1;
    attr.use_clockid=1;
    attr.clockid=CLOCK_MONOTONIC;
    data.fd=int(syscall(SYS_perf_event_open,&attr,0,-1,-1,PERF_FLAG_FD_CLOEXEC));
    if (data.fd<0) return fail(L,errno);
    const long page=sysconf(_SC_PAGESIZE);
    if (page<=0) return fail(L,EINVAL);
    for (unsigned pages=8192;pages>=64;pages/=2) {
        data.bytes=size_t(page)*(pages+1);
        auto ptr=mmap(nullptr,data.bytes,PROT_READ|PROT_WRITE,MAP_SHARED,data.fd,0);
        if (ptr!=MAP_FAILED) {
            data.meta=static_cast<perf_event_mmap_page*>(ptr);
            break;
        }
    }
    if (!data.meta) return fail(L,errno);
    if (data.meta->data_offset!=size_t(page) ||
        data.meta->data_size+size_t(page)!=data.bytes) return fail(L,EIO);
    int fd=open(target,O_CREAT|O_EXCL|O_WRONLY|O_CLOEXEC|O_NOFOLLOW,0600);
    if (fd<0) return fail(L,errno);
    data.file=fdopen(fd,"w");
    if (!data.file) {const int error=errno;close(fd);return fail(L,error);}
    getrusage(RUSAGE_THREAD,&data.usage);
    data.start=ns(CLOCK_MONOTONIC);
    data.cpu=ns(CLOCK_THREAD_CPUTIME_ID);
    if (ioctl(data.fd,PERF_EVENT_IOC_ENABLE,0)) return fail(L,errno);
    pushNumber(L,1);
    return 1;
}

int mark(void* L) {
    if (data.fd<0 || !number) return 0;
    const double id=number(L,1);
    if (data.markCount>=maxMarks || !(id>=0 && id<65536)) {++data.missedMarks;return 0;}
    marks[data.markCount++]={ns(CLOCK_MONOTONIC)-data.start,unsigned(id)};
    return 0;
}

// dlpi_addr is the ELF load bias. Offsets here match nm's st_value even
// when the executable mapping starts several pages into a shared object.
int module(dl_phdr_info* info,size_t,void*) {
    for (unsigned i=0;i<info->dlpi_phnum;++i) {
        const auto& seg=info->dlpi_phdr[i];
        if (seg.p_type!=PT_LOAD || !(seg.p_flags&PF_X) || !seg.p_memsz) continue;
        if (data.regions>=maxRegions) return 1;
        const char* file=info->dlpi_name;
        if (!file || !*file) file="srcds";
        if (auto slash=strrchr(file,'/')) file=slash+1;
        const auto start=info->dlpi_addr+seg.p_vaddr;
        unsigned id=++data.regions;
        regions[id-1]={start,start+seg.p_memsz,info->dlpi_addr,id};
        fprintf(data.file,"m\t%u\t%s\n",id,file);
    }
    return 0;
}
void locate(u64 address) {
    static unsigned last=0;
    if (last>=data.regions) last=0;
    for (unsigned k=0;k<data.regions;++k) {
        const auto i=(last+k)%data.regions;
        auto& r=regions[i];
        if (address>=r.start && address<r.stop) {
            fprintf(data.file,"\t%u:%llx",r.index,(unsigned long long)(address-r.base));
            last=i;
            return;
        }
    }
    // JIT traces and other anonymous mappings have no public ELF symbols.
    fputs("\t0:0",data.file);
}
u64 read64(const unsigned char* p) {u64 v;memcpy(&v,p,sizeof(v));return v;}
int end(void* L) {
    if (data.fd<0 || tid()!=data.tid) return fail(L,EINVAL);
    if (ioctl(data.fd,PERF_EVENT_IOC_DISABLE,0)) return fail(L,errno);
    const u64 cpu=ns(CLOCK_THREAD_CPUTIME_ID)-data.cpu;
    const u64 elapsed=ns(CLOCK_MONOTONIC)-data.start;
    rusage usage{};
    getrusage(RUSAGE_THREAD,&usage);
    auto& m=*data.meta;
    const u64 head=__atomic_load_n(&m.data_head,__ATOMIC_ACQUIRE);
    auto ring=reinterpret_cast<const unsigned char*>(&m)+m.data_offset;
    // Never advance data_tail while collecting. The kernel discards new
    // records if full. Check occupancy even if no final LOST record fits.
    bool valid=head<m.data_size && m.data_size-head>4096 && data.missedMarks==0;
    auto f=data.file;
    fprintf(f,"sst-sample-v1\tperiod_ns=%llu\tthread_ns=%llu\telapsed_ns=%llu\tuser_us=%llu\tsystem_us=%llu"
              "\tused=%llu\tcapacity=%llu\tchains=%u\tdepth=64\tvoluntary=%ld\tinvoluntary=%ld\n",
            (unsigned long long)data.period,(unsigned long long)cpu,(unsigned long long)elapsed,
            (unsigned long long)(micros(usage.ru_utime)-micros(data.usage.ru_utime)),
            (unsigned long long)(micros(usage.ru_stime)-micros(data.usage.ru_stime)),
            (unsigned long long)head,(unsigned long long)m.data_size,unsigned(data.chains),
            usage.ru_nvcsw-data.usage.ru_nvcsw,usage.ru_nivcsw-data.usage.ru_nivcsw);
    if (dl_iterate_phdr(module,nullptr)!=0) valid=false;
    for (unsigned i=0;i<data.markCount;++i)
        fprintf(f,"t\t%llu\t%u\n",(unsigned long long)marks[i].ns,marks[i].id);
    unsigned count=0,other=0;
    u64 tail=0;
    while (tail+sizeof(perf_event_header)<=head && head<=m.data_size) {
        perf_event_header h{};
        memcpy(&h,ring+tail,sizeof(h));
        if (h.size<sizeof(h) || tail+h.size>head) {valid=false;break;}
        const auto p=ring+tail+sizeof(h);
        tail+=h.size;
        if (h.type!=PERF_RECORD_SAMPLE) {
            ++other;
            if (h.type==PERF_RECORD_LOST || h.type==PERF_RECORD_THROTTLE) valid=false;
            continue;
        }
        if (h.size<(data.chains?32:24)) {valid=false;break;}
        const u64 ip=read64(p), stamp=read64(p+8);
        if (stamp<data.start || stamp>data.start+elapsed) {valid=false;break;}
        fprintf(f,"s\t%llu",(unsigned long long)(stamp-data.start));
        locate(ip);
        if (data.chains) {
            const u64 size=read64(p+16);
            if (size>(h.size-32u)/8u) {valid=false;break;}
            bool first=true;
            for (u64 j=0;j<size;++j) {
                const u64 frame=read64(p+24+8*j);
                if (!frame || frame>=u64(PERF_CONTEXT_MAX)) continue;
                if (!(first && frame==ip)) locate(frame-1); // parent return PC
                first=false;
            }
        }
        fputc('\n',f);
        ++count;
    }
    valid=valid && tail==head && count!=0;
    fprintf(f,"end\tcount=%u\tother=%u\tmissed_marks=%u\tvalid=%u\n",count,other,data.missedMarks,unsigned(valid));
    if (fflush(f) || ferror(f)) valid=false;
    release();
    pushNumber(L,valid ? 1 : 0);
    return 1;
}
} // namespace sampler

API int gmod13_open(void* L) {
    neutral_open(L);
    auto lib=dlopen("lua_shared.so",RTLD_LAZY|RTLD_NOLOAD);
    auto lookup=[lib](const char* symbol){return dlsym(lib ? lib : RTLD_DEFAULT,symbol);};
    const auto closure=reinterpret_cast<PushClosure>(lookup("lua_pushcclosure"));
    const auto set=reinterpret_cast<SetField>(lookup("lua_setfield"));
    sampler::number=reinterpret_cast<sampler::ToNumber>(lookup("lua_tonumber"));
    if (lib) dlclose(lib);
    if (!pushNumber || !closure || !set) return 0;
    auto add=[&](const char* name,Callback cb){closure(L,cb,0);set(L,-10002,name);};
    add("SSTProfileBegin",sampler::begin);
    add("SSTProfileMark",sampler::mark);
    add("SSTProfileEnd",sampler::end);
    return 0;
}
API int gmod13_close(void* L) {
    sampler::release();
    return neutral_close(L);
}
