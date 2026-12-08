//! Keep the pet runner's software surface unchanged; choose the editor renderer per OS.
pub fn native_options(viewport: eframe::egui::ViewportBuilder) -> eframe::NativeOptions {
    let options = eframe::NativeOptions {
        viewport,
        ..Default::default()
    };
    #[cfg(windows)]
    {
        let mut options = options;
        options.renderer = eframe::Renderer::Wgpu;
        if let eframe::egui_wgpu::WgpuSetup::CreateNew(setup) = &mut options.wgpu_options.wgpu_setup
        {
            setup.instance_descriptor.backends = wgpu::Backends::DX12;
            // Prefer a surface-compatible physical GPU, then allow WARP where
            // no physical adapter can render. Never select an incompatible surface.
            setup.native_adapter_selector = Some(std::sync::Arc::new(|adapters, surface| {
                let compatible = |adapter: &&wgpu::Adapter| {
                    surface.is_none_or(|s| adapter.is_surface_supported(s))
                };
                let hardware = adapters
                    .iter()
                    .filter(compatible)
                    .find(|adapter| adapter.get_info().device_type != wgpu::DeviceType::Cpu);
                hardware
                    .or_else(|| adapters.iter().find(compatible))
                    .cloned()
                    .ok_or_else(|| "No surface-compatible Direct3D 12 adapter".to_owned())
            }));
        }
        options
    }
    #[cfg(not(windows))]
    {
        options
    }
}

#[cfg(all(test, windows))]
mod tests {
    #[test]
    fn windows_editor_uses_d3d12() {
        let options = super::native_options(eframe::egui::ViewportBuilder::default());
        assert!(matches!(options.renderer, eframe::Renderer::Wgpu));
        match options.wgpu_options.wgpu_setup {
            eframe::egui_wgpu::WgpuSetup::CreateNew(setup) => {
                assert_eq!(setup.instance_descriptor.backends, wgpu::Backends::DX12);
                assert!(setup.native_adapter_selector.is_some());
            }
            _ => panic!("unexpected renderer setup"),
        }
    }
}
