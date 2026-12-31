// macOS, current SDK. Measure one already-running Companion process.
// clang -O2 companion/Scripts/MeasureDisplay.c -framework IOKit -framework CoreFoundation -o measure-display
// ./measure-display PID 60 [--trace]
#include <CoreFoundation/CoreFoundation.h>
#include <IOKit/ps/IOPowerSources.h>
#include <err.h>
#include <inttypes.h>
#include <libproc.h>
#include <limits.h>
#include <mach/mach_time.h>
#include <math.h>
#include <notify.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/resource.h>
#include <unistd.h>

typedef struct rusage_info_v6 Usage;

static int positive(const char *s, int limit) {
    if (!*s || s[strspn(s, "0123456789")]) return 0;
    long n = strtol(s, NULL, 10);
    return n > 0 && n <= limit ? (int)n : 0;
}

static void check_target(pid_t pid) {
    struct proc_bsdinfo b;
    if (proc_pidinfo(pid, PROC_PIDTBSDINFO, 0, &b, sizeof b) != sizeof b ||
        b.pbi_pid != (uint32_t)pid || (b.pbi_flags & PROC_FLAG_INEXIT) ||
        b.pbi_uid != geteuid() || b.pbi_ruid != getuid() ||
        strncmp(b.pbi_comm, "LightRing", sizeof b.pbi_comm))
        errx(1, "Expected a running LightRing process owned by this user");
}

static Usage sample(pid_t pid) {
    Usage u = {0};
    check_target(pid);
    if (proc_pid_rusage(pid, RUSAGE_INFO_V6, (rusage_info_t *)&u) ||
        !u.ri_proc_start_abstime || u.ri_proc_exit_abstime)
        errx(1, "Live process counters unavailable");
    check_target(pid);
    return u;
}

static int compare(const void *a, const void *b) {
    uint64_t x = *(const uint64_t *)a, y = *(const uint64_t *)b;
    return (x > y) - (x < y);
}

static double median_mib(uint64_t *data, size_t n) {
    qsort(data, n, sizeof *data, compare);
    return ((double)data[(n - 1) / 2] + data[n / 2]) / (2.0 * 1024 * 1024);
}

enum Source { UNKNOWN, AC, BATTERY };
static const char *const sources[] = {"Unknown", "AC", "Battery"};

static enum Source power_source(void) {
    CFTypeRef info = IOPSCopyPowerSourcesInfo();
    if (!info) return UNKNOWN;
    CFStringRef key = IOPSGetProvidingPowerSourceType(info);
    enum Source value = UNKNOWN;
    if (key && CFEqual(key, CFSTR(kIOPMACPowerKey))) value = AC;
    else if (key && CFEqual(key, CFSTR(kIOPMBatteryPowerKey))) value = BATTERY;
    CFRelease(info);
    return value;
}

// Only count entries returned by the populated query. The sizing query can
// include unused capacity. No descriptor target, thread name or path is read.
static int open_fds(pid_t pid) {
    int size = proc_pidinfo(pid, PROC_PIDLISTFDS, 0, NULL, 0);
    const int unit = sizeof(struct proc_fdinfo);
    if (size <= 0 || size > INT_MAX - 32 * unit) errx(1, "FD sizing unavailable");
    size += 32 * unit;
    void *entries = malloc(size);
    if (!entries) errx(1, "Allocation failed");
    int used = proc_pidinfo(pid, PROC_PIDLISTFDS, 0, entries, size);
    free(entries);
    if (used <= 0 || used >= size || used % unit) errx(1, "Incomplete FD sample");
    return used / unit;
}

static void values(const Usage *a, const Usage *b, double dt, double hz, double phys, double rss) {
    double cpu = (double)(b->ri_user_time - a->ri_user_time) +
                 (double)(b->ri_system_time - a->ri_system_time);
    uint64_t wakes = b->ri_interrupt_wkups - a->ri_interrupt_wkups;
    printf("%.6f,%.6f,", dt, 100 * cpu / hz / dt);
    // CPU energy attributed to the process. An unavailable counter is not zero power.
    if (b->ri_energy_nj) printf("%.6f", (b->ri_energy_nj - a->ri_energy_nj) / (1e6 * dt));
    else printf("NA");
    printf(",%.3f,%.3f,%" PRIu64 ",%.6f,%" PRIu64, phys, rss, wakes, wakes / dt,
           b->ri_pkg_idle_wkups - a->ri_pkg_idle_wkups);
}

int main(int argc, char **argv) {
    int trace = argc == 4 && !strcmp(argv[3], "--trace");
    pid_t pid = (argc == 3 || trace) ? positive(argv[1], INT_MAX) : 0;
    int seconds = (argc == 3 || trace) ? positive(argv[2], 86400) : 0;
    if (pid < 2 || !seconds) errx(2, "Usage: measure-display PID seconds (1..86400) [--trace]");
    mach_timebase_info_data_t tb;
    if (mach_timebase_info(&tb) != KERN_SUCCESS || !tb.numer || !tb.denom)
        errx(1, "Clock unavailable");
    const double hz = 1e9 * tb.denom / tb.numer;
    size_t count = (size_t)seconds + 1;
    uint64_t *phys = NULL, *rss = NULL;
    int token = NOTIFY_TOKEN_INVALID, changed = 0;
    enum Source first = UNKNOWN;
    if (trace) {
        check_target(pid);
        // Catch a rapid switch back between one-second observations too.
        int pending;
        if (notify_register_check(kIOPSNotifyPowerSource, &token) != NOTIFY_STATUS_OK)
            token = NOTIFY_TOKEN_INVALID;
        else if (notify_check(token, &pending) != NOTIFY_STATUS_OK) {
            notify_cancel(token);
            token = NOTIFY_TOKEN_INVALID;
        }
        first = power_source();
        puts("elapsed_s,seconds,cpu_pct_one_core,cpu_mW,footprint_end_MiB,rss_end_MiB,"
             "interrupt_wakeups,interrupt_per_s,platform_idle_wakeups,fds_end,threads_end,"
             "source_start,source_end,source_changed");
        if (fflush(stdout)) errx(1, "Cannot write trace");
    } else {
        phys = calloc(count, sizeof *phys);
        rss = calloc(count, sizeof *rss);
        if (!phys || !rss) errx(1, "Allocation failed");
    }

    Usage start = sample(pid), prev = start, base = start;
    uint64_t t0 = mach_absolute_time(), c0 = mach_continuous_time(), t = t0, since = t0;
    if (!trace) {
        phys[0] = start.ri_phys_footprint;
        rss[0] = start.ri_resident_size;
    }
    for (size_t i = 1; i < count; ++i) {
        if (mach_wait_until(t0 + (uint64_t)(i * hz)) != KERN_SUCCESS)
            errx(1, "Measurement interrupted");
        Usage u = sample(pid);
        t = mach_absolute_time();
        // Only the continuous clock advances during system sleep.
        double elapsed = (t - t0) / hz, continuous = (mach_continuous_time() - c0) / hz;
        if (fabs(continuous - elapsed) > 0.05 || fabs(elapsed - i) > 0.5)
            errx(1, "Sleep or scheduling gap detected; repeat measurement");
        if (u.ri_proc_start_abstime != start.ri_proc_start_abstime ||
            u.ri_user_time < prev.ri_user_time || u.ri_system_time < prev.ri_system_time ||
            u.ri_energy_nj < prev.ri_energy_nj || u.ri_interrupt_wkups < prev.ri_interrupt_wkups ||
            u.ri_pkg_idle_wkups < prev.ri_pkg_idle_wkups)
            errx(1, "Process identity or counter discontinuity");
        prev = u;
        if (!trace) {
            phys[i] = u.ri_phys_footprint;
            rss[i] = u.ri_resident_size;
            continue;
        }

        enum Source current = power_source();
        int pending = 0;
        if (token != NOTIFY_TOKEN_INVALID && notify_check(token, &pending) != NOTIFY_STATUS_OK) {
            notify_cancel(token);
            token = NOTIFY_TOKEN_INVALID;
            pending = 0;
        }
        if (current != first || pending) changed = 1;
        if (i % 5 && i + 1 != count) continue;

        struct proc_taskinfo task;
        check_target(pid);
        int fds = open_fds(pid);
        if (proc_pidinfo(pid, PROC_PIDTASKINFO, 0, &task, sizeof task) != sizeof task ||
            task.pti_threadnum < 1 || sample(pid).ri_proc_start_abstime != start.ri_proc_start_abstime)
            errx(1, "Target changed or thread count unavailable");
        printf("%.6f,", elapsed);
        values(&base, &u, (t - since) / hz, hz, u.ri_phys_footprint / 1048576.0, u.ri_resident_size / 1048576.0);
        // A missed notification can hide a switch back between samples.
        const char *transition = changed ? "1" :
            (token == NOTIFY_TOKEN_INVALID || first == UNKNOWN ? "NA" : "0");
        printf(",%d,%d,%s,%s,%s\n", fds, task.pti_threadnum, sources[first], sources[current], transition);
        if (fflush(stdout)) errx(1, "Cannot write trace");
        base = u;
        since = t;
        first = current;
        changed = 0;
    }

    if (token != NOTIFY_TOKEN_INVALID) notify_cancel(token);
    if (!trace) {
        puts("seconds,cpu_pct_one_core,cpu_mW,footprint_median_MiB,rss_median_MiB,"
             "interrupt_wakeups,interrupt_per_s,platform_idle_wakeups");
        values(&start, &prev, (t - t0) / hz, hz, median_mib(phys, count), median_mib(rss, count));
        putchar('\n');
        free(phys);
        free(rss);
    }
    return 0;
}
