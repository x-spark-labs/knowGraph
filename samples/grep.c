#include <stdbool.h>
#include <stdio.h>
#include <string.h>

static bool line_matches(const char *line, const char *pattern) {
    return strstr(line, pattern) != NULL;
}

static void print_match(const char *line, int line_number) {
    printf("%d:%s", line_number, line);
}

int main(int argc, char *argv[]) {
    if (argc < 2) {
        fprintf(stderr, "usage: grep PATTERN\n");
        return 1;
    }

    const char *pattern = argv[1];
    char buffer[1024];
    int line_number = 0;

    while (fgets(buffer, sizeof(buffer), stdin) != NULL) {
        line_number++;
        if (line_matches(buffer, pattern)) {
            print_match(buffer, line_number);
        }
    }

    return 0;
}
