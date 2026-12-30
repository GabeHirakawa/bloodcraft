//! `examples/greeter` in Rust, for format.md. Build it with
//! rustc --edition 2021 --target wasm32-unknown-unknown --crate-type cdylib -O -C strip=symbols greeter.rs

use std::sync::atomic::{AtomicU32, Ordering};

#[link(wasm_import_module = "env")]
extern "C" {
    fn bloodcraft_ask(pointer: *const u8, length: u32) -> u32;
    fn bloodcraft_take(pointer: *mut u8, room: u32);
}

static VISITS: AtomicU32 = AtomicU32::new(0);

/// Fetches the event, or the reply to the last request.
fn take(length: u32) -> Vec<u8> {
    let mut bytes = vec![0; length as usize];
    unsafe { bloodcraft_take(bytes.as_mut_ptr(), length) };
    bytes
}

fn ask(request: &[u8]) -> Vec<u8> {
    take(unsafe { bloodcraft_ask(request.as_ptr(), request.len() as u32) })
}

#[no_mangle]
pub extern "C" fn bloodcraft_handle(length: u32) -> u32 {
    let event = take(length);
    match event[0] {
        // Start. Listen (0) to Join, which is event 5.
        0 => {
            let mut request = vec![0];
            request.extend((1u32 << 5).to_le_bytes());
            ask(&request);
        }
        // Join: 16 bytes of uuid, 4 for the length of the name, then the name.
        5 => {
            let visits = VISITS.fetch_add(1, Ordering::Relaxed) + 1;
            let name = String::from_utf8_lossy(&event[21..]);
            let text = format!("Welcome, {name}! You are visitor {visits}.");
            // Tell (3) the same uuid this text, which is plain.
            let mut request = vec![3];
            request.extend(&event[1..17]);
            request.extend((text.len() as u32).to_le_bytes());
            request.extend(text.as_bytes());
            request.push(0);
            ask(&request);
        }
        _ => {}
    }
    0
}
