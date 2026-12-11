//! Cocoa-only premultiplied ARGB presentation. No softbuffer/XRGB conversion.
use objc2::{class, msg_send, rc::Retained, runtime::{AnyObject, Bool}};
use raw_window_handle::{HasWindowHandle, RawWindowHandle};
use objc2_foundation::NSRect;
use winit::{monitor::MonitorHandle, platform::macos::MonitorHandleExtMacOS};
use std::{ffi::c_void, num::NonZeroU32, ops::{Deref, DerefMut}, ptr, rc::Rc};
use winit::window::Window;

type CfRef = *const c_void;
#[link(name = "CoreFoundation", kind = "framework")]
unsafe extern "C" {
    fn CFDataCreate(allocator: CfRef, bytes: *const u8, length: isize) -> CfRef;
    fn CFRelease(value: CfRef);
}
#[link(name = "CoreGraphics", kind = "framework")]
unsafe extern "C" {
    fn CGDisplayBounds(display: u32) -> NSRect;
    fn CGWindowLevelForKey(key: i32) -> i32;
    fn CGDataProviderCreateWithCFData(data: CfRef) -> CfRef;
    fn CGColorSpaceCreateDeviceRGB() -> CfRef;
    fn CGImageCreate(width: usize, height: usize, bits_per_component: usize,
        bits_per_pixel: usize, bytes_per_row: usize, color_space: CfRef,
        bitmap_info: u32, provider: CfRef, decode: *const f64,
        interpolate: bool, intent: i32) -> CfRef;
}
#[link(name = "QuartzCore", kind = "framework")]
unsafe extern "C" {
    static kCAFilterNearest: *const AnyObject;
}

// Own a Core Foundation create-rule reference; release on every exit path.
struct Cf(CfRef);
impl Cf {
    fn new(value: CfRef) -> Result<Self, ()> {
        if value.is_null() { Err(()) } else { Ok(Self(value)) }
    }
}
impl Drop for Cf {
    fn drop(&mut self) {
        unsafe { CFRelease(self.0) };
    }
}

/// Global Cocoa/Quartz desktop coordinates in points, top-left origin.
/// Never multiply a monitor's global origin by its backing scale.
pub fn monitor_rect(monitor: &MonitorHandle, work_area: bool) -> (f32, f32, f32, f32) {
    unsafe {
        let bounds = CGDisplayBounds(monitor.native_id());
        let x = bounds.origin.x;
        let y = bounds.origin.y;
        let w = bounds.size.width;
        let h = bounds.size.height;
        if work_area && let Some(screen) = monitor.ns_screen() {
            let screen = screen.cast::<AnyObject>();
            if !screen.is_null() {
                let frame: NSRect = msg_send![screen, frame];
                let visible: NSRect = msg_send![screen, visibleFrame];
                let left = x + visible.origin.x - frame.origin.x;
                let top = y + frame.origin.y + frame.size.height - visible.origin.y - visible.size.height;
                if visible.size.width > 0.0 && visible.size.height > 0.0 {
                    return (left as f32, top as f32, (left + visible.size.width) as f32, (top + visible.size.height) as f32);
                }
            }
        }
        (x as f32, y as f32, (x + w) as f32, (y + h) as f32)
    }
}

// Public CoreGraphics window-level keys (CGWindowLevel.h). Overlay is
// above the ordinary status/Dock levels but below screen-saver/shielding.
const NORMAL_WINDOW_LEVEL_KEY: i32 = 4;
const OVERLAY_WINDOW_LEVEL_KEY: i32 = 15;
// These borderless decorative windows have no normal window-cycle or
// managed Mission Control role. Use an explicit, non-conflicting policy.
const PET_COLLECTION_BEHAVIOR: usize = (1 << 0) | (1 << 4) | (1 << 6) | (1 << 8);

/// Apply the user-selected level without ordering or activating the window.
/// Keep normal windows normal; only the explicit always-on-top mode uses
/// the overlay level. Never raise above the lock screen or screen saver.
pub fn set_topmost(window: &Window, topmost: bool) {
    let Ok(handle) = window.window_handle() else { return; };
    let RawWindowHandle::AppKit(handle) = handle.as_raw() else { return; };
    let view = handle.ns_view.as_ptr().cast::<AnyObject>();
    unsafe {
        let native: *mut AnyObject = msg_send![view, window];
        if native.is_null() { return; }
        let key = if topmost { OVERLAY_WINDOW_LEVEL_KEY } else { NORMAL_WINDOW_LEVEL_KEY };
        let level = CGWindowLevelForKey(key) as isize;
        let current: isize = msg_send![native, level];
        if current != level {
            let _: () = msg_send![native, setLevel: level];
        }
        // AppKit's default role changes with level (non-normal windows
        // default to transient). Explicitly reapply our stationary policy
        // after every intentional level change, before ordering the window.
        let behavior: usize = msg_send![native, collectionBehavior];
        if current != level || behavior != PET_COLLECTION_BEHAVIOR {
            let _: () = msg_send![native, setCollectionBehavior: PET_COLLECTION_BEHAVIOR];
        }
    }
}

/// Winit 0.30.13's set_visible(true) invokes makeKeyAndOrderFront.
/// Use a one-shot non-activating order only on intentional visibility changes.
pub fn set_visible(window: &Window, visible: bool) {
    let Ok(handle) = window.window_handle() else { return; };
    let RawWindowHandle::AppKit(handle) = handle.as_raw() else { return; };
    let view = handle.ns_view.as_ptr().cast::<AnyObject>();
    unsafe {
        let native: *mut AnyObject = msg_send![view, window];
        if native.is_null() { return; }
        if visible {
            let _: () = msg_send![native, orderFrontRegardless];
        } else {
            let _: () = msg_send![native, orderOut: ptr::null::<AnyObject>()];
        }
    }
}

fn rgba_bytes(pixels: &[u32]) -> Vec<u8> {
    let mut bytes = Vec::with_capacity(pixels.len() * 4);
    for &p in pixels {
        let a = (p >> 24) as u8;
        // Inputs are already premultiplied ARGB. Do not multiply alpha twice.
        bytes.extend_from_slice(&[
            ((p >> 16) as u8).min(a), ((p >> 8) as u8).min(a), (p as u8).min(a), a,
        ]);
    }
    bytes
}

pub struct MacSurface {
    // AppKit owns and redraws the view's backing layer. Keep the actual
    // sprite on an independently retained child, never on that backing layer.
    artwork: Retained<AnyObject>,
    window: Rc<Window>,
    pixels: Vec<u32>,
    width: u32,
    height: u32,
}

impl MacSurface {
    pub fn new(window: Rc<Window>) -> Result<Self, ()> {
        // Called only from winit's main-thread window/event callbacks; the
        // retained Rc keeps the NSView alive for all subsequent presentations.
        let handle = window.window_handle().map_err(|_| ())?;
        let RawWindowHandle::AppKit(handle) = handle.as_raw() else { return Err(()); };
        let view = handle.ns_view.as_ptr().cast::<AnyObject>();
        let artwork = unsafe {
            let native: *mut AnyObject = msg_send![view, window];
            if native.is_null() { return Err(()); }
            let clear: *mut AnyObject = msg_send![class!(NSColor), clearColor];
            let _: () = msg_send![native, setOpaque: Bool::NO];
            let _: () = msg_send![native, setBackgroundColor: clear];
            let _: () = msg_send![native, setHasShadow: Bool::NO];
            let _: () = msg_send![native, setHidesOnDeactivate: Bool::NO];
            // A decorative window must not be removed by application hiding.
            let _: () = msg_send![native, setCanHide: Bool::NO];
            // Join Spaces without activating the application. Stationary
            // and ignores-cycle exclude this decorative overlay from cycling.
            // Clear mutually exclusive move-to-active/managed/transient and
            // fullscreen-primary/none behavior before setting auxiliary.
            let _: () = msg_send![native, setCollectionBehavior: PET_COLLECTION_BEHAVIOR];
            let _: () = msg_send![view, setWantsLayer: Bool::YES];
            let host: *mut AnyObject = msg_send![view, layer];
            if host.is_null() { return Err(()); }
            let _: () = msg_send![host, setOpaque: Bool::NO];
            let raw: *mut AnyObject = msg_send![class!(CALayer), layer];
            let artwork = Retained::retain(raw).ok_or(())?;
            let layer = Retained::as_ptr(&artwork).cast_mut();
            let _: () = msg_send![layer, setOpaque: Bool::NO];
            let _: () = msg_send![layer, setMagnificationFilter: kCAFilterNearest];
            let _: () = msg_send![layer, setMinificationFilter: kCAFilterNearest];
            let bounds: NSRect = msg_send![host, bounds];
            let _: () = msg_send![layer, setFrame: bounds];
            let _: () = msg_send![host, addSublayer: layer];
            artwork
        };
        Ok(Self { artwork, window, pixels: Vec::new(), width: 0, height: 0 })
    }

    /// Re-render even if the animation frame is cached when AppKit has
    /// replaced the backing layer or invalidated the child's contents.
    pub fn needs_rebind(&self) -> bool {
        let Ok(handle) = self.window.window_handle() else { return true; };
        let RawWindowHandle::AppKit(handle) = handle.as_raw() else { return true; };
        let view = handle.ns_view.as_ptr().cast::<AnyObject>();
        let layer = Retained::as_ptr(&self.artwork).cast_mut();
        unsafe {
            let host: *mut AnyObject = msg_send![view, layer];
            let parent: *mut AnyObject = msg_send![layer, superlayer];
            let contents: *mut AnyObject = msg_send![layer, contents];
            host.is_null() || parent != host || contents.is_null()
        }
    }

    pub fn resize(&mut self, width: NonZeroU32, height: NonZeroU32) -> Result<(), ()> {
        let len = (width.get() as usize).checked_mul(height.get() as usize).ok_or(())?;
        if len != self.pixels.len() {
            if len > self.pixels.len() {
                self.pixels.try_reserve(len - self.pixels.len()).map_err(|_| ())?;
            }
            self.pixels.resize(len, 0);
        }
        self.width = width.get();
        self.height = height.get();
        Ok(())
    }

    pub fn buffer_mut(&mut self) -> Result<MacBuffer<'_>, ()> {
        if self.width == 0 || self.height == 0 { return Err(()); }
        Ok(MacBuffer(self))
    }
}

impl Drop for MacSurface {
    fn drop(&mut self) {
        // Explicitly detach our owned child before the window is released;
        // recreation cannot leave duplicate sprite layers on a live NSView.
        unsafe {
            let layer = Retained::as_ptr(&self.artwork).cast_mut();
            let _: () = msg_send![layer, removeFromSuperlayer];
        }
    }
}

pub struct MacBuffer<'a>(&'a mut MacSurface);
impl Deref for MacBuffer<'_> {
    type Target = [u32];
    fn deref(&self) -> &[u32] { &self.0.pixels }
}
impl DerefMut for MacBuffer<'_> {
    fn deref_mut(&mut self) -> &mut [u32] { &mut self.0.pixels }
}
impl MacBuffer<'_> {
    pub fn present(self) -> Result<(), ()> {
        let surface = self.0;
        let handle = surface.window.window_handle().map_err(|_| ())?;
        let RawWindowHandle::AppKit(handle) = handle.as_raw() else { return Err(()); };
        let view = handle.ns_view.as_ptr().cast::<AnyObject>();
        let bytes = rgba_bytes(&surface.pixels);
        let length = isize::try_from(bytes.len()).map_err(|_| ())?;
        // CFData copies the bytes. CGImage retains its provider and CALayer
        // retains the image, so no buffer outlives the allocation backing it.
        unsafe {
            let data = Cf::new(CFDataCreate(ptr::null(), bytes.as_ptr(), length))?;
            let provider = Cf::new(CGDataProviderCreateWithCFData(data.0))?;
            let colors = Cf::new(CGColorSpaceCreateDeviceRGB())?;
            // kCGBitmapByteOrder32Big | kCGImageAlphaPremultipliedLast.
            let image = Cf::new(CGImageCreate(surface.width as usize, surface.height as usize,
                8, 32, surface.width as usize * 4, colors.0, (4 << 12) | 1,
                provider.0, ptr::null(), false, 0))?;
            let host: *mut AnyObject = msg_send![view, layer];
            if host.is_null() { return Err(()); }
            let layer = Retained::as_ptr(&surface.artwork).cast_mut();
            let _: () = msg_send![class!(CATransaction), begin];
            let _: () = msg_send![class!(CATransaction), setDisableActions: Bool::YES];
            let parent: *mut AnyObject = msg_send![layer, superlayer];
            if parent != host {
                let _: () = msg_send![layer, removeFromSuperlayer];
                let _: () = msg_send![host, addSublayer: layer];
            }
            let bounds: NSRect = msg_send![host, bounds];
            let _: () = msg_send![layer, setFrame: bounds];
            let _: () = msg_send![layer, setContentsScale: surface.window.scale_factor()];
            let _: () = msg_send![layer, setContents: image.0.cast::<AnyObject>()];
            let _: () = msg_send![class!(CATransaction), commit];
        }
        Ok(())
    }
}

#[cfg(test)]
mod tests {
    use super::{rgba_bytes, PET_COLLECTION_BEHAVIOR, NORMAL_WINDOW_LEVEL_KEY, OVERLAY_WINDOW_LEVEL_KEY};
    #[test]
    fn overlay_policy_excludes_conflicting_roles() {
        assert_eq!(PET_COLLECTION_BEHAVIOR, 0x151);
        assert_eq!(PET_COLLECTION_BEHAVIOR & ((1 << 1) | (1 << 2) | (1 << 3) | (1 << 5) | (1 << 7) | (1 << 9)), 0);
        assert_ne!(NORMAL_WINDOW_LEVEL_KEY, OVERLAY_WINDOW_LEVEL_KEY);
    }
    #[test]
    fn preserves_alpha_and_premultiplied_channels() {
        assert_eq!(rgba_bytes(&[0, 0xffff8000, 0x80402010, 0x00ffffff]),
            [0,0,0,0, 255,128,0,255, 64,32,16,128, 0,0,0,0]);
    }
}
