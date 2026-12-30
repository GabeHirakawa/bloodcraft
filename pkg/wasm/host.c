// Runs plugins with Wasmtime, whose library is opened only when there is a plugin to run. So a server
// without plugins neither needs the library nor pays for it.
//
// A plugin runs on a stack of its own. When it asks the server for something, `bloodcraft_wasm_step` returns
// to the server's code, which answers and steps on. So nothing here calls back into the server, and no pointer
// to its state leaves Blood.
//
// All functions here may run on several threads at once, as long as each `Guest` is used by one at a time: Wasmtime shares
// its engine between threads, and everything else is in the `Guest`. `wasm.Guest` in Blood sees to the latter.
//
// The declarations below are the part of the C API of Wasmtime 48 that this file uses, a release with long-term
// support. `tools/wasmtime/download.sh` says how to compare them with Wasmtime's own headers.
#define _GNU_SOURCE
#include <dlfcn.h>
#include <pthread.h>
#include <signal.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>

#ifndef BLOODCRAFT_WASMTIME_HEADERS
typedef struct wasm_config_t wasm_config_t;
typedef struct wasm_engine_t wasm_engine_t;
typedef struct wasm_valtype_t wasm_valtype_t;
typedef struct wasm_functype_t wasm_functype_t;
typedef struct wasm_trap_t wasm_trap_t;
typedef struct { size_t size; wasm_valtype_t **data; } wasm_valtype_vec_t;
typedef struct { size_t size; char *data; } wasm_byte_vec_t;
typedef struct wasmtime_error wasmtime_error_t;
typedef struct wasmtime_store wasmtime_store_t;
typedef struct wasmtime_context wasmtime_context_t;
typedef struct wasmtime_module wasmtime_module_t;
typedef struct wasmtime_linker wasmtime_linker_t;
typedef struct wasmtime_caller wasmtime_caller_t;
typedef struct wasmtime_call_future wasmtime_call_future_t;
typedef struct { uint64_t store_id; void *__private; } wasmtime_func_t;
typedef struct { struct { uint64_t store_id; uint32_t __private1; }; uint32_t __private2; } wasmtime_memory_t;
typedef struct { uint64_t store_id; size_t __private; } wasmtime_instance_t;
typedef struct {
    uint8_t kind;
    union { wasmtime_func_t func; wasmtime_memory_t memory; uint64_t room[3]; } of;
} wasmtime_extern_t;
typedef struct {
    uint8_t kind;
    union { int32_t i32; int64_t i64; _Alignas(8) uint8_t room[24]; } of;
} wasmtime_val_t;
typedef struct {
    bool (*callback)(void *env);
    void *env;
    void (*finalizer)(void *);
} wasmtime_async_continuation_t;
typedef wasm_trap_t *(*wasmtime_func_callback_t)(
    void *env, wasmtime_caller_t *caller, const wasmtime_val_t *args, size_t nargs, wasmtime_val_t *results,
    size_t nresults);
typedef void (*wasmtime_func_async_callback_t)(
    void *env, wasmtime_caller_t *caller, const wasmtime_val_t *args, size_t nargs, wasmtime_val_t *results,
    size_t nresults, wasm_trap_t **trap_ret, wasmtime_async_continuation_t *continuation_ret);
#define WASMTIME_I32 0
#define WASMTIME_I64 1
#define WASMTIME_EXTERN_FUNC 0
#define WASMTIME_EXTERN_MEMORY 3
#define WASM_I32 0
#define WASM_I64 1
#endif

#define FUNCTIONS(X) \
    X(wasm_config_t *, wasm_config_new, (void)) \
    X(void, wasmtime_config_epoch_interruption_set, (wasm_config_t *, bool)) \
    X(void, wasmtime_config_signals_based_traps_set, (wasm_config_t *, bool)) \
    X(void, wasmtime_config_max_wasm_stack_set, (wasm_config_t *, size_t)) \
    X(wasm_engine_t *, wasm_engine_new_with_config, (wasm_config_t *)) \
    X(void, wasmtime_engine_increment_epoch, (const wasm_engine_t *)) \
    X(wasmtime_store_t *, wasmtime_store_new, (wasm_engine_t *, void *, void (*)(void *))) \
    X(void, wasmtime_store_delete, (wasmtime_store_t *)) \
    X(wasmtime_context_t *, wasmtime_store_context, (wasmtime_store_t *)) \
    X(void, wasmtime_store_limiter, (wasmtime_store_t *, int64_t, int64_t, int64_t, int64_t, int64_t)) \
    X(void, wasmtime_context_set_epoch_deadline, (wasmtime_context_t *, uint64_t)) \
    X(wasmtime_error_t *, wasmtime_module_new, (wasm_engine_t *, const uint8_t *, size_t, wasmtime_module_t **)) \
    X(void, wasmtime_module_delete, (wasmtime_module_t *)) \
    X(wasmtime_linker_t *, wasmtime_linker_new, (wasm_engine_t *)) \
    X(void, wasmtime_linker_delete, (wasmtime_linker_t *)) \
    X(wasm_valtype_t *, wasm_valtype_new, (uint8_t)) \
    X(void, wasm_valtype_vec_new, (wasm_valtype_vec_t *, size_t, wasm_valtype_t *const *)) \
    X(wasm_functype_t *, wasm_functype_new, (wasm_valtype_vec_t *, wasm_valtype_vec_t *)) \
    X(void, wasm_functype_delete, (wasm_functype_t *)) \
    X(wasmtime_error_t *, wasmtime_linker_define_func, \
      (wasmtime_linker_t *, const char *, size_t, const char *, size_t, const wasm_functype_t *, \
       wasmtime_func_callback_t, void *, void (*)(void *))) \
    X(wasmtime_error_t *, wasmtime_linker_define_async_func, \
      (wasmtime_linker_t *, const char *, size_t, const char *, size_t, const wasm_functype_t *, \
       wasmtime_func_async_callback_t, void *, void (*)(void *))) \
    X(wasmtime_call_future_t *, wasmtime_linker_instantiate_async, \
      (const wasmtime_linker_t *, wasmtime_context_t *, const wasmtime_module_t *, wasmtime_instance_t *, \
       wasm_trap_t **, wasmtime_error_t **)) \
    X(bool, wasmtime_instance_export_get, \
      (wasmtime_context_t *, const wasmtime_instance_t *, const char *, size_t, wasmtime_extern_t *)) \
    X(wasmtime_call_future_t *, wasmtime_func_call_async, \
      (wasmtime_context_t *, const wasmtime_func_t *, const wasmtime_val_t *, size_t, wasmtime_val_t *, size_t, \
       wasm_trap_t **, wasmtime_error_t **)) \
    X(bool, wasmtime_call_future_poll, (wasmtime_call_future_t *)) \
    X(void, wasmtime_call_future_delete, (wasmtime_call_future_t *)) \
    X(uint8_t *, wasmtime_memory_data, (wasmtime_context_t *, const wasmtime_memory_t *)) \
    X(size_t, wasmtime_memory_data_size, (const wasmtime_context_t *, const wasmtime_memory_t *)) \
    X(bool, wasmtime_caller_export_get, (wasmtime_caller_t *, const char *, size_t, wasmtime_extern_t *)) \
    X(wasmtime_context_t *, wasmtime_caller_context, (wasmtime_caller_t *)) \
    X(wasm_trap_t *, wasmtime_trap_new, (const char *, size_t)) \
    X(void, wasm_trap_message, (const wasm_trap_t *, wasm_byte_vec_t *)) \
    X(void, wasm_trap_delete, (wasm_trap_t *)) \
    X(void, wasmtime_error_message, (const wasmtime_error_t *, wasm_byte_vec_t *)) \
    X(void, wasmtime_error_delete, (wasmtime_error_t *)) \
    X(void, wasm_byte_vec_delete, (wasm_byte_vec_t *))

#define POINTER(result, name, parameters) result(*name) parameters;
static struct { FUNCTIONS(POINTER) } api;

// More than any request or answer needs: a file of 16 MB, its name and their lengths. A plugin that passes it is broken.
#define MOST_BYTES ((16u << 20) + 1024)
#define EPOCH_NS 10000000L
#define PLUGIN_STACK (512u << 10)
#define MODULE "env"

enum { DONE = 0, ASKS = 1, FAILED = 2 };

typedef struct { uint8_t *data; size_t len, room; } Buffer;

typedef struct Guest {
    wasmtime_store_t *store;
    wasmtime_context_t *context;
    wasmtime_linker_t *linker;
    wasmtime_module_t *module;
    wasmtime_instance_t instance;
    wasmtime_func_t handle;
    wasmtime_call_future_t *future;
    wasm_trap_t *trap;
    wasmtime_error_t *error;
    wasmtime_val_t argument, result;
    wasmtime_val_t *waiting;
    bool starts, broken;
    // How long its start may run, until that began.
    uint32_t start_epochs;
    // A number that the plugin keeps, see `keep`.
    int64_t kept;
    // What the plugin asks or answers, and what the server gives it: an event or a reply.
    Buffer from, answer, to;
    // The function that handles its events.
    char entry[64];
    char why[512];
} Guest;

static wasm_engine_t *engine;
static pthread_mutex_t opening = PTHREAD_MUTEX_INITIALIZER;
// How many plugins run now, each on its own thread. The time that the server takes for its answers is not theirs.
static int running;

static bool fill(Buffer *b, const uint8_t *bytes, size_t len) {
    if (len > b->room) {
        size_t room = len < 256 ? 256 : len * 2;
        uint8_t *data = realloc(b->data, room);
        if (!data) return false;
        b->data = data;
        b->room = room;
    }
    if (len) memcpy(b->data, bytes, len);
    b->len = len;
    return true;
}

static void say(char *out, size_t room, const char *text, size_t len) {
    if (!room) return;
    if (len >= room) len = room - 1;
    memcpy(out, text, len);
    out[len] = 0;
}

// Interrupts plugins that never return: each call may run for a number of epochs.
static void *count_epochs(void *unused) {
    (void)unused;
    struct timespec pause = {0, EPOCH_NS};
    for (;;) {
        nanosleep(&pause, NULL);
        if (__atomic_load_n(&running, __ATOMIC_RELAXED)) api.wasmtime_engine_increment_epoch(__atomic_load_n(&engine, __ATOMIC_ACQUIRE));
    }
    return NULL;
}

static int32_t open_library(const uint8_t *name, size_t len, uint8_t *why, size_t room) {
    if (engine) return 1;
    char path[4096];
    say(path, sizeof path, (const char *)name, len);
    void *library = dlopen(path, RTLD_NOW | RTLD_LOCAL);
    if (!library) {
        const char *error = dlerror();
        say((char *)why, room, error, strlen(error));
        return 0;
    }
#define FIND(result, name, parameters) \
    *(void **)&api.name = dlsym(library, #name); \
    if (!api.name) { \
        say((char *)why, room, "it is not Wasmtime 48: it has no " #name, strlen("it is not Wasmtime 48: it has no " #name)); \
        return 0; \
    }
    FUNCTIONS(FIND)
    wasm_config_t *config = api.wasm_config_new();
    api.wasmtime_config_epoch_interruption_set(config, true);
    // Blood has its own handlers for signals, so plugins check their memory accesses themselves.
    api.wasmtime_config_signals_based_traps_set(config, false);
    api.wasmtime_config_max_wasm_stack_set(config, PLUGIN_STACK);
    wasm_engine_t *made = api.wasm_engine_new_with_config(config);
    if (!made) { say((char *)why, room, "it does not start", 17); return 0; }

    // The thread leaves all signals to the server's own.
    sigset_t all, before;
    sigfillset(&all);
    pthread_sigmask(SIG_SETMASK, &all, &before);
    pthread_t clock;
    int failed = pthread_create(&clock, NULL, count_epochs, NULL);
    pthread_sigmask(SIG_SETMASK, &before, NULL);
    if (failed) {
        say((char *)why, room, "no thread for its clock", 23);
        return 0;
    }
    pthread_detach(clock);
    // Last, for whoever looks at it without the lock.
    __atomic_store_n(&engine, made, __ATOMIC_RELEASE);
    return 1;
}

// Opens Wasmtime's library. Returns whether that worked, and otherwise writes why not.
int32_t bloodcraft_wasm_open(const uint8_t *name, size_t len, uint8_t *why, size_t room) {
    pthread_mutex_lock(&opening);
    int32_t opened = open_library(name, len, why, room);
    pthread_mutex_unlock(&opening);
    return opened;
}

static bool memory_of(wasmtime_caller_t *caller, uint8_t **data, size_t *size) {
    wasmtime_extern_t item;
    if (!api.wasmtime_caller_export_get(caller, "memory", 6, &item) || item.kind != WASMTIME_EXTERN_MEMORY) return false;
    wasmtime_context_t *context = api.wasmtime_caller_context(caller);
    *data = api.wasmtime_memory_data(context, &item.of.memory);
    *size = api.wasmtime_memory_data_size(context, &item.of.memory);
    return true;
}

static wasm_trap_t *trap_of(const char *text) { return api.wasmtime_trap_new(text, strlen(text)); }

// Copies bytes that the plugin named out of its memory.
static wasm_trap_t *read_guest(wasmtime_caller_t *caller, const wasmtime_val_t *args, Buffer *into) {
    uint8_t *data;
    size_t size;
    size_t at = (uint32_t)args[0].of.i32, len = (uint32_t)args[1].of.i32;
    if (!memory_of(caller, &data, &size)) return trap_of("the plugin exports no memory");
    if (at > size || len > size - at) return trap_of("bytes outside the plugin's memory");
    if (len > MOST_BYTES || !fill(into, data + at, len)) return trap_of("too many bytes at once");
    return NULL;
}

static bool is_answered(void *env) {
    Guest *guest = env;
    return guest->waiting == NULL;
}

// `bloodcraft_ask(pointer, length) -> length of the reply`
static void ask(void *env, wasmtime_caller_t *caller, const wasmtime_val_t *args, size_t nargs,
                wasmtime_val_t *results, size_t nresults, wasm_trap_t **trap_ret,
                wasmtime_async_continuation_t *continuation_ret) {
    (void)nargs, (void)nresults;
    Guest *guest = env;
    *trap_ret = read_guest(caller, args, &guest->from);
    guest->waiting = *trap_ret ? NULL : results;
    continuation_ret->callback = is_answered;
    continuation_ret->env = guest;
    continuation_ret->finalizer = NULL;
}

// `bloodcraft_take(pointer, room)` copies the event or the last reply to the plugin, which made room for all of it.
static wasm_trap_t *take(void *env, wasmtime_caller_t *caller, const wasmtime_val_t *args, size_t nargs,
                         wasmtime_val_t *results, size_t nresults) {
    (void)nargs, (void)results, (void)nresults;
    Guest *guest = env;
    uint8_t *data;
    size_t size, at = (uint32_t)args[0].of.i32, room = (uint32_t)args[1].of.i32;
    if (!memory_of(caller, &data, &size)) return trap_of("the plugin exports no memory");
    if (at > size || room > size - at) return trap_of("bytes outside the plugin's memory");
    if (guest->to.len > room) return trap_of("no room for all bytes");
    if (guest->to.len) memcpy(data + at, guest->to.data, guest->to.len);
    return NULL;
}

// `bloodcraft_answer(pointer, length)` is what the plugin says to the event.
static wasm_trap_t *answer(void *env, wasmtime_caller_t *caller, const wasmtime_val_t *args, size_t nargs,
                           wasmtime_val_t *results, size_t nresults) {
    (void)nargs, (void)results, (void)nresults;
    Guest *guest = env;
    return read_guest(caller, args, &guest->answer);
}

// `bloodcraft_keep(number)` and `bloodcraft_kept() -> number` hold one number between events, for languages without
// global variables, such as Blood. It starts as 0.
static wasm_trap_t *keep(void *env, wasmtime_caller_t *caller, const wasmtime_val_t *args, size_t nargs,
                         wasmtime_val_t *results, size_t nresults) {
    (void)caller, (void)nargs, (void)results, (void)nresults;
    ((Guest *)env)->kept = args[0].of.i64;
    return NULL;
}

static wasm_trap_t *kept(void *env, wasmtime_caller_t *caller, const wasmtime_val_t *args, size_t nargs,
                         wasmtime_val_t *results, size_t nresults) {
    (void)caller, (void)args, (void)nargs, (void)nresults;
    results[0].kind = WASMTIME_I64;
    results[0].of.i64 = ((Guest *)env)->kept;
    return NULL;
}

// The type of a function whose parameters and results `in` and `out` spell: i for 32 bits, l for 64.
static wasm_functype_t *type_of(const char *in, const char *out) {
    wasm_valtype_vec_t both[2];
    const char *spelled[2] = {in, out};
    for (int side = 0; side < 2; side++) {
        wasm_valtype_t *types[2] = {NULL, NULL};
        size_t count = strlen(spelled[side]);
        for (size_t i = 0; i < count; i++) types[i] = api.wasm_valtype_new(spelled[side][i] == 'l' ? WASM_I64 : WASM_I32);
        api.wasm_valtype_vec_new(&both[side], count, types);
    }
    return api.wasm_functype_new(&both[0], &both[1]);
}

// Lets plugins import a function that answers at once.
static void offer(Guest *guest, const char *name, const char *in, const char *out, wasmtime_func_callback_t function) {
    if (guest->error) return;
    wasm_functype_t *type = type_of(in, out);
    guest->error = api.wasmtime_linker_define_func(
        guest->linker, MODULE, strlen(MODULE), name, strlen(name), type, function, guest, NULL);
    api.wasm_functype_delete(type);
}

// Ends the call that is under way and notes why, if it failed.
static int32_t finish(Guest *guest) {
    if (guest->future) api.wasmtime_call_future_delete(guest->future);
    guest->future = NULL;
    guest->waiting = NULL;
    if (!guest->trap && !guest->error) return DONE;
    wasm_byte_vec_t text;
    if (guest->error) api.wasmtime_error_message(guest->error, &text);
    else api.wasm_trap_message(guest->trap, &text);
    say(guest->why, sizeof guest->why, text.data, text.size);
    api.wasm_byte_vec_delete(&text);
    if (guest->error) api.wasmtime_error_delete(guest->error);
    if (guest->trap) api.wasm_trap_delete(guest->trap);
    guest->error = NULL;
    guest->trap = NULL;
    guest->broken = true;
    return FAILED;
}

static int32_t broke(Guest *guest, const char *why) {
    say(guest->why, sizeof guest->why, why, strlen(why));
    guest->broken = true;
    return FAILED;
}

// Compiles a plugin. The next steps run its start. NULL only without memory; what is wrong with the plugin
// comes out of the first step.
Guest *bloodcraft_wasm_new(const uint8_t *code, size_t len, const uint8_t *entry, size_t entry_len, uint64_t most_memory, uint32_t epochs) {
    Guest *guest = calloc(1, sizeof *guest);
    if (!guest || !__atomic_load_n(&engine, __ATOMIC_ACQUIRE)) { free(guest); return NULL; }
    guest->starts = true;
    say(guest->entry, sizeof guest->entry, (const char *)entry, entry_len);
    guest->error = api.wasmtime_module_new(engine, code, len, &guest->module);
    if (guest->error) return guest;
    guest->store = api.wasmtime_store_new(engine, NULL, NULL);
    guest->context = api.wasmtime_store_context(guest->store);
    api.wasmtime_store_limiter(guest->store, (int64_t)most_memory, 100000, 1, 4, 1);
    guest->start_epochs = epochs;
    guest->linker = api.wasmtime_linker_new(engine);
    wasm_functype_t *type = type_of("ii", "i");
    guest->error = api.wasmtime_linker_define_async_func(
        guest->linker, MODULE, strlen(MODULE), "bloodcraft_ask", strlen("bloodcraft_ask"), type, ask, guest, NULL);
    api.wasm_functype_delete(type);
    offer(guest, "bloodcraft_take", "ii", "", take);
    offer(guest, "bloodcraft_answer", "ii", "", answer);
    offer(guest, "bloodcraft_keep", "l", "", keep);
    offer(guest, "bloodcraft_kept", "", "l", kept);
    if (!guest->error) {
        guest->future = api.wasmtime_linker_instantiate_async(
            guest->linker, guest->context, guest->module, &guest->instance, &guest->trap, &guest->error);
    }
    return guest;
}

// Hands the plugin an event. The next steps run what it does with it.
void bloodcraft_wasm_begin(Guest *guest, const uint8_t *event, size_t len, uint32_t epochs) {
    if (guest->broken || guest->future) return;
    guest->answer.len = 0;
    if (!fill(&guest->to, event, len)) { broke(guest, "no memory for an event"); return; }
    api.wasmtime_context_set_epoch_deadline(guest->context, epochs);
    guest->argument.kind = WASMTIME_I32;
    guest->argument.of.i32 = (int32_t)len;
    guest->future = api.wasmtime_func_call_async(
        guest->context, &guest->handle, &guest->argument, 1, &guest->result, 1, &guest->trap, &guest->error);
}

// Lets the plugin run until it is done, asks for something or fails.
int32_t bloodcraft_wasm_step(Guest *guest) {
    if (guest->broken) return FAILED;
    if (guest->error) return finish(guest);
    if (!guest->future) return DONE;
    // Not when it was made: other plugins ran since.
    if (guest->start_epochs) api.wasmtime_context_set_epoch_deadline(guest->context, guest->start_epochs);
    guest->start_epochs = 0;
    __atomic_add_fetch(&running, 1, __ATOMIC_RELAXED);
    bool is_done = api.wasmtime_call_future_poll(guest->future);
    __atomic_sub_fetch(&running, 1, __ATOMIC_RELAXED);
    if (!is_done) return ASKS;
    int32_t state = finish(guest);
    if (state != DONE || !guest->starts) return state;
    guest->starts = false;
    wasmtime_extern_t item;
    if (!api.wasmtime_instance_export_get(guest->context, &guest->instance, guest->entry, strlen(guest->entry), &item)
        || item.kind != WASMTIME_EXTERN_FUNC) {
        char why[128];
        snprintf(why, sizeof why, "it exports no function %s", guest->entry);
        return broke(guest, why);
    }
    guest->handle = item.of.func;
    return DONE;
}

// Answers what the plugin asked.
void bloodcraft_wasm_reply(Guest *guest, const uint8_t *reply, size_t len) {
    if (!guest->waiting) return;
    // Without memory the plugin gets an empty reply, which it takes for a refusal.
    if (!fill(&guest->to, reply, len)) guest->to.len = 0;
    guest->waiting[0].kind = WASMTIME_I32;
    guest->waiting[0].of.i32 = (int32_t)guest->to.len;
    guest->waiting = NULL;
}

// What the last event's handler returned.
int32_t bloodcraft_wasm_result(const Guest *guest) { return guest->result.of.i32; }

// Copies what the plugin asks (0), what it answered (1) or why it broke (2), if there is room for all of it. Returns
// how many bytes that are.
uint64_t bloodcraft_wasm_read(const Guest *guest, int32_t which, uint8_t *out, size_t room) {
    const uint8_t *from = which == 0 ? guest->from.data : which == 1 ? guest->answer.data : (const uint8_t *)guest->why;
    size_t len = which == 0 ? guest->from.len : which == 1 ? guest->answer.len : strlen(guest->why);
    if (len && len <= room) memcpy(out, from, len);
    return len;
}

void bloodcraft_wasm_free(Guest *guest) {
    if (guest->future) api.wasmtime_call_future_delete(guest->future);
    if (guest->error) api.wasmtime_error_delete(guest->error);
    if (guest->trap) api.wasm_trap_delete(guest->trap);
    if (guest->linker) api.wasmtime_linker_delete(guest->linker);
    if (guest->store) api.wasmtime_store_delete(guest->store);
    if (guest->module) api.wasmtime_module_delete(guest->module);
    free(guest->from.data);
    free(guest->answer.data);
    free(guest->to.data);
    free(guest);
}
