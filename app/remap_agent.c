// Launch agent helper: runs /usr/bin/hidutil with this program's arguments.
// It must accept launchd's IOKit "keyboard plugged in" event, otherwise launchd
// keeps relaunching it, and plain scripts can't do that.
#include <dispatch/dispatch.h>
#include <spawn.h>
#include <stdlib.h>
#include <sys/wait.h>
#include <unistd.h>
#include <xpc/xpc.h>

extern char **environ;

static void run_hidutil(char **argv) {
    pid_t pid;
    if (posix_spawn(&pid, "/usr/bin/hidutil", NULL, NULL, argv, environ) == 0)
        waitpid(pid, NULL, 0);
}

int main(int argc, char **argv) {
    (void)argc;
    argv[0] = "hidutil";
    xpc_set_event_stream_handler("com.apple.iokit.matching", dispatch_get_main_queue(),
                                 ^(xpc_object_t event) { (void)event; });
    // The USB device appears before its HID services, so wait, and retry once.
    dispatch_after(dispatch_time(DISPATCH_TIME_NOW, 2 * NSEC_PER_SEC), dispatch_get_main_queue(), ^{
        run_hidutil(argv);
        sleep(3);
        run_hidutil(argv);
        exit(0);
    });
    dispatch_main();
}
