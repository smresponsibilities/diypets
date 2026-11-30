#[cfg(not(feature="ai-onnx"))]
fn main() {
    eprintln!("This standalone inference CLI requires --features ai-onnx");
    std::process::exit(2);
}
#[cfg(feature="ai-onnx")]
fn main() -> anyhow::Result<()> { ai::run() }

#[cfg(feature="ai-onnx")]
mod ai {
    use anyhow::{Result, ensure};
    use clap::{Parser, Subcommand, ValueEnum};
    use diypets_ai_runtime::{animator_2d::{Animator, Options, Schedule}, manifest::Registry, postprocess};
    use image::RgbaImage;
    use std::{path::PathBuf, fs, time::Instant};
    #[derive(Parser)]
    struct Cli { #[command(subcommand)] command: Command }
    #[derive(Subcommand)]
    enum Command { AnimateAi(Args) }
    #[derive(Clone,Copy,ValueEnum)]
    enum Action { Idle, Walk, Run, Hop, Sit, #[value(name="pet_react", alias="pet-react")] PetReact }
    #[derive(clap::Args)]
    struct Args {
        #[arg(long)] input: PathBuf,
        #[arg(long)] model_dir: Option<PathBuf>,
        #[arg(long, value_enum)] action: Action,
        #[arg(long,default_value_t=12)] steps:usize,
        #[arg(long,default_value_t=2.5)] cfg:f32,
        #[arg(long,default_value_t=42)] seed:u64,
        #[arg(long)] palette_lock:bool,
        #[arg(long)] baseline_lock:bool,
        #[arg(long)] outline_lock:bool,
        #[arg(long)] grid_lock:bool,
        #[arg(long)] shifted_schedule:bool,
        #[arg(long)] out_dir:PathBuf,
        #[arg(long)] noise_f32:Option<PathBuf>,
        #[arg(long)] clean_f32:bool,
    }
    pub fn run()->Result<()> {
        let Command::AnimateAi(a)=Cli::parse().command;
        let sprite=image::open(&a.input)?.to_rgba8();
        ensure!(sprite.dimensions()==(128,128),"input must be 128x128");
        let grid=postprocess::detect_grid(&sprite);
        let registry=Registry::load(a.model_dir.as_deref())?;
        let start=Instant::now();
        let mut model=Animator::load(&registry)?;
        let load_ms=start.elapsed().as_millis();
        let noise=if let Some(p)=a.noise_f32 {
            let b=fs::read(p)?; ensure!(b.len()%4==0,"invalid f32 noise file");
            Some(b.chunks_exact(4).map(|v|f32::from_le_bytes(v.try_into().unwrap())).collect::<Vec<_>>())
        } else {None};
        let schedule=if a.shifted_schedule {Schedule::Shifted} else {Schedule::TrainingLinear};
        let timer=Instant::now();
        let heads=model.animate(&sprite,a.action as i64,Options{steps:a.steps,cfg:a.cfg,seed:a.seed,schedule},noise.as_deref())?;
        let inference_ms=timer.elapsed().as_millis();
        let mut anim=heads.decode()?;
        fs::create_dir_all(&a.out_dir)?;
        let palette=postprocess::palette(&sprite);
        let mut strip=RgbaImage::new(128*8,128);
        let mut raw_strip=strip.clone();
        for (i,frame) in anim.frames.iter_mut().enumerate() {
            image::imageops::replace(&mut raw_strip,frame,(i*128) as i64,0);
            if a.palette_lock {postprocess::lock_palette(frame,&palette);}
            if a.grid_lock {postprocess::lock_grid(frame,grid);}
            if a.outline_lock {postprocess::lock_outline(frame,&sprite,grid); }
            if a.baseline_lock && matches!(a.action,Action::Idle|Action::Walk) {
                if let Some(y)=postprocess::baseline(&sprite){postprocess::lock_baseline(frame,y,grid);}
            }
            frame.save(a.out_dir.join(format!("frame_{i:02}.png")))?;
            image::imageops::replace(&mut strip,frame,(i*128) as i64,0);
        }
        strip.save(a.out_dir.join("sprite_strip.png"))?;
        raw_strip.save(a.out_dir.join("raw_strip.png"))?;
        anim.part_mask.save(a.out_dir.join("part_mask.png"))?;
        anim.torso.save(a.out_dir.join("torso_inpaint.png"))?;
        fs::write(a.out_dir.join("joints.json"),serde_json::to_vec_pretty(&anim.joints)?)?;
        if a.clean_f32 {
            let data:Vec<u8>=heads.clean.iter().flat_map(|x|x.to_le_bytes()).collect();
            fs::write(a.out_dir.join("clean.f32"),data)?;
        }
        let metrics=serde_json::json!({"steps":a.steps,"cfg":a.cfg,"seed":a.seed,"schedule":schedule,"load_ms":load_ms,"inference_ms":inference_ms,"grid_scale":grid.scale,"grid_origin":[grid.x,grid.y],"palette_lock":a.palette_lock,"baseline_lock":a.baseline_lock,"outline_lock":a.outline_lock,"grid_lock":a.grid_lock,"palette_colors":palette.len()});
        fs::write(a.out_dir.join("metrics.json"),serde_json::to_vec_pretty(&metrics)?)?;
        Ok(())
    }
}
