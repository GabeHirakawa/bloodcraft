// The functions that the server gives plugins. They exist only there, so tests, which run without a server, may use
// everything of a plugin but these.
#include <stddef.h>
#include <stdint.h>

#ifdef __wasm__
#define FROM_SERVER(name) __attribute__((import_module("env"), import_name(name))) extern
FROM_SERVER("bloodcraft_ask") uint32_t ask(const uint8_t *request, size_t len);
FROM_SERVER("bloodcraft_take") void take(uint8_t *into, size_t room);
FROM_SERVER("bloodcraft_answer") void answer(const uint8_t *text, size_t len);
FROM_SERVER("bloodcraft_keep") void keep(uint64_t number);
FROM_SERVER("bloodcraft_kept") uint64_t kept(void);
#else
#include <stdio.h>
#include <stdlib.h>
static void missing(void) {
    fputs("a plugin asked for the server, but none runs it\n", stderr);
    abort();
}
static uint32_t ask(const uint8_t *request, size_t len) { (void)request, (void)len, missing(); return 0; }
static void take(uint8_t *into, size_t room) { (void)into, (void)room, missing(); }
static void answer(const uint8_t *text, size_t len) { (void)text, (void)len, missing(); }
static void keep(uint64_t number) { (void)number, missing(); }
static uint64_t kept(void) { missing(); return 0; }
#endif

uint32_t bloodcraft_plugin_ask(const uint8_t *request, size_t len) { return ask(request, len); }
void bloodcraft_plugin_take(uint8_t *into, size_t room) { take(into, room); }
void bloodcraft_plugin_answer(const uint8_t *text, size_t len) { answer(text, len); }
void bloodcraft_plugin_keep(uint64_t number) { keep(number); }
uint64_t bloodcraft_plugin_kept(void) { return kept(); }
