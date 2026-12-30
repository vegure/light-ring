// macOS, current SDK. Measure one already-running Companion process.
// clang -O2 companion/Scripts/MeasureDisplay.c -o measure-display
// ./measure-display PID 60
#include <err.h>
#include <inttypes.h>
#include <libproc.h>
#include <limits.h>
#include <mach/mach_time.h>
#include <math.h>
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

int main(int argc, char **argv) {
    pid_t pid = argc == 3 ? positive(argv[1], INT_MAX) : 0;
    int seconds = argc == 3 ? positive(argv[2], 86400) : 0;
    if (pid < 2 || !seconds) errx(2, "Usage: measure-display PID seconds (1..86400)");
    mach_timebase_info_data_t tb;
    if (mach_timebase_info(&tb) != KERN_SUCCESS || !tb.numer || !tb.denom)
        errx(1, "Clock unavailable");
    const double hz = 1e9 * tb.denom / tb.numer;
    size_t count = (size_t)seconds + 1;
    uint64_t *phys = calloc(count, sizeof *phys), *rss = calloc(count, sizeof *rss);
    if (!phys || !rss) errx(1, "Allocation failed");

    Usage start = sample(pid), prev = start;
    uint64_t t0 = mach_absolute_time(), c0 = mach_continuous_time(), t = t0;
    phys[0] = start.ri_phys_footprint;
    rss[0] = start.ri_resident_size;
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
        phys[i] = u.ri_phys_footprint;
        rss[i] = u.ri_resident_size;
        prev = u;
    }

    double dt = (t - t0) / hz;
    double cpu = (double)(prev.ri_user_time - start.ri_user_time) +
                 (double)(prev.ri_system_time - start.ri_system_time);
    uint64_t wakes = prev.ri_interrupt_wkups - start.ri_interrupt_wkups;
    puts("seconds,cpu_pct_one_core,cpu_mW,footprint_median_MiB,rss_median_MiB,"
         "interrupt_wakeups,interrupt_per_s,platform_idle_wakeups");
    printf("%.6f,%.6f,", dt, 100 * cpu / hz / dt);
    // CPU energy attributed to the process. An unavailable counter is not zero power.
    if (prev.ri_energy_nj) printf("%.6f", (prev.ri_energy_nj - start.ri_energy_nj) / (1e6 * dt));
    else printf("NA");
    printf(",%.3f,%.3f,%" PRIu64 ",%.6f,%" PRIu64 "\n",
           median_mib(phys, count), median_mib(rss, count), wakes, wakes / dt,
           prev.ri_pkg_idle_wkups - start.ri_pkg_idle_wkups);
    free(phys);
    free(rss);
    return 0;
}
