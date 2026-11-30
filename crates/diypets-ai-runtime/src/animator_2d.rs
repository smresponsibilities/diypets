use anyhow::{Context, Result, ensure};
use image::{RgbaImage, Rgba, GrayImage, Luma};
use ort::value::Tensor;
use rand::{SeedableRng, rngs::StdRng};
use rand_distr::{Distribution, StandardNormal};
use serde::{Serialize, Deserialize};
use crate::{manifest::Registry, runtime::{Model, floats}};
pub const SIDE: usize = 128;
pub const PIXELS: usize = SIDE * SIDE;
pub const NOISE_LEN: usize = 8 * 4 * PIXELS;
pub const TOKEN_LEN: usize = 256 * 768;

#[derive(Debug, Clone, Copy, Serialize, Deserialize, PartialEq)]
pub enum Schedule { TrainingLinear, Shifted }
#[derive(Debug, Clone, Copy)]
pub struct Options { pub steps: usize, pub cfg: f32, pub seed: u64, pub schedule: Schedule }
impl Default for Options {
    fn default() -> Self { Self { steps: 12, cfg: 2.5, seed: 42, schedule: Schedule::TrainingLinear } }
}
pub struct Heads { pub clean: Vec<f32>, pub parts: Vec<f32>, pub joints: Vec<f32>, pub torso: Vec<f32> }
pub trait Denoiser {
    fn predict(&mut self, x: &[f32], t: f32, reference: &[f32], action: i64, tokens: &[f32]) -> Result<Heads>;
}
pub struct Animator { pub encoder: Model, pub denoiser: Model }
impl Animator {
    pub fn load(registry: &Registry) -> Result<Self> {
        Ok(Self { encoder: Model::load(registry,"dinov2-vitb14")?, denoiser: Model::load(registry,"diypets-2d-pro")? })
    }
    pub fn encode_dino_tokens(&mut self, sprite: &RgbaImage) -> Result<Vec<f32>> {
        let rgb = preprocess_dino(sprite)?;
        let v = self.encoder.float_input("pixel_values", &[1,3,224,224], &rgb)?;
        let outputs = self.encoder.session.run(ort::inputs!["pixel_values" => v])?;
        floats(outputs.get("x_norm_patchtokens").context("missing x_norm_patchtokens")?, &[1,256,768])
    }
    pub fn animate(&mut self, sprite: &RgbaImage, action: i64, options: Options, noise: Option<&[f32]>) -> Result<Heads> {
        let tokens = self.encode_dino_tokens(sprite)?;
        sample_animation_heun(&mut self.denoiser, &reference(sprite)?, &tokens, action, options, noise)
    }
}
pub fn reference(sprite: &RgbaImage) -> Result<Vec<f32>> {
    ensure!(sprite.dimensions() == (128,128), "input must be 128x128 RGBA");
    let mut out = vec![0.;4*PIXELS];
    for (i,p) in sprite.pixels().enumerate() {
        for c in 0..4 { out[c*PIXELS+i] = p[c] as f32 / 127.5 - 1.; }
    }
    Ok(out)
}
pub fn preprocess_dino(sprite: &RgbaImage) -> Result<Vec<f32>> {
    ensure!(sprite.dimensions() == (128,128), "input must be 128x128 RGBA");
    let mut out = vec![0.;3*224*224];
    let means = [0.485,0.456,0.406]; let stds = [0.229,0.224,0.225];
    let composite = |x:u32,y:u32,c:usize| {
        let p = sprite.get_pixel(x,y); let a = p[3] as f32 / 255.;
        p[c] as f32 / 255. * a + 0.5*(1.-a)
    };
    for y in 0..224 { for x in 0..224 {
        let sx = ((x as f32+0.5)*128./224.-0.5).clamp(0.,127.);
        let sy = ((y as f32+0.5)*128./224.-0.5).clamp(0.,127.);
        let ix = sx.floor() as u32; let iy = sy.floor() as u32;
        let dx = sx-ix as f32; let dy = sy-iy as f32;
        for c in 0..3 {
            let a = composite(ix,iy,c)*(1.-dx)+composite((ix+1).min(127),iy,c)*dx;
            let b = composite(ix,(iy+1).min(127),c)*(1.-dx)+composite((ix+1).min(127),(iy+1).min(127),c)*dx;
            out[c*224*224+y*224+x] = (a*(1.-dy)+b*dy-means[c])/stds[c];
        }
    }}
    Ok(out)
}
impl Denoiser for Model {
    fn predict(&mut self, x: &[f32], t: f32, reference: &[f32], action: i64, tokens: &[f32]) -> Result<Heads> {
        let a = self.float_input("noisy_rgba", &[1,8,4,128,128], x)?;
        let b = self.float_input("flow_t", &[1], &[t])?;
        let c = self.float_input("reference_rgba", &[1,4,128,128], reference)?;
        let d = Tensor::from_array(([1usize], vec![action]))?;
        let e = self.float_input("dino_tokens", &[1,256,768], tokens)?;
        let o = self.session.run(ort::inputs!["noisy_rgba"=>a, "flow_t"=>b, "reference_rgba"=>c, "action_id"=>d, "dino_tokens"=>e])?;
        Ok(Heads { clean: floats(o.get("x0_pred").context("missing x0_pred")?, &[1,8,4,128,128])?,
            parts: floats(o.get("part_logits").context("missing part_logits")?, &[1,10,128,128])?,
            joints: floats(o.get("joint_heatmaps").context("missing joint_heatmaps")?, &[1,9,128,128])?,
            torso: floats(o.get("torso_rgba").context("missing torso_rgba")?, &[1,4,128,128])? })
    }
}
fn guided(model: &mut impl Denoiser, x: &[f32], t:f32, r:&[f32], a:i64, ctx:&[f32], zero:&[f32], cfg:f32) -> Result<Heads> {
    let mut c = model.predict(x,t,r,a,ctx)?;
    ensure!(c.clean.len()==x.len(), "bad conditional shape");
    if cfg != 1. {
        let u = model.predict(x,t,r,6,zero)?;
        ensure!(u.clean.len()==x.len(), "bad unconditional shape");
        for (c,u) in c.clean.iter_mut().zip(u.clean) { *c = u + cfg*(*c-u); }
    }
    ensure!(c.clean.iter().all(|v|v.is_finite()), "non-finite guided result");
    Ok(c)
}
pub fn sample_animation_heun(model: &mut impl Denoiser, r:&[f32], ctx:&[f32], a:i64, opt:Options, initial:Option<&[f32]>) -> Result<Heads> {
    ensure!((2..=1000).contains(&opt.steps) && opt.cfg.is_finite() && opt.cfg >= 0. && (0..6).contains(&a), "invalid sampler options");
    ensure!(r.len()==4*PIXELS && ctx.len()==TOKEN_LEN, "invalid conditioning shapes");
    let mut rng = StdRng::seed_from_u64(opt.seed);
    let mut x:Vec<f32> = initial.map(|v|v.to_vec()).unwrap_or_else(|| (0..NOISE_LEN).map(|_| StandardNormal.sample(&mut rng)).collect());
    ensure!(x.len()==NOISE_LEN && x.iter().all(|v|v.is_finite()), "invalid noise tensor");
    let zero = vec![0.;ctx.len()];
    let time = |i:usize| { let f=i as f32/opt.steps as f32; match opt.schedule { Schedule::TrainingLinear=>1.-0.95*f, Schedule::Shifted=>(1.-f).powf(1.25) } };
    for i in 0..opt.steps {
        let t=time(i); let n=time(i+1); let dt=n-t;
        let c=guided(model,&x,t,r,a,ctx,&zero,opt.cfg)?;
        if opt.schedule==Schedule::Shifted && i+1==opt.steps { return Ok(c); }
        let v:Vec<_>=x.iter().zip(c.clean).map(|(z,p)|(z-p)/t.max(0.05)).collect();
        let e:Vec<_>=x.iter().zip(&v).map(|(z,v)|z+dt*v).collect();
        let d=guided(model,&e,n,r,a,ctx,&zero,opt.cfg)?;
        for j in 0..x.len() { x[j] += 0.5*dt*(v[j]+(e[j]-d.clean[j])/n.max(0.05)); }
    }
    guided(model,&x,0.05,r,a,ctx,&zero,opt.cfg)
}
fn rgba(v:&[f32])->RgbaImage {
    RgbaImage::from_fn(128,128,|x,y| { let i=y as usize*128+x as usize;
        Rgba(std::array::from_fn(|c|((v[c*PIXELS+i].clamp(-1.,1.)+1.)*127.5).round() as u8)) })
}
pub struct Animation { pub frames: Vec<RgbaImage>, pub part_mask: GrayImage, pub joints: Vec<[usize;2]>, pub torso: RgbaImage }
impl Heads {
    pub fn decode(&self) -> Result<Animation> {
        ensure!(self.clean.len()==NOISE_LEN && self.parts.len()==10*PIXELS && self.joints.len()==9*PIXELS && self.torso.len()==4*PIXELS,"invalid output size");
        let peak=|v:&[f32]|v.iter().enumerate().max_by(|a,b|a.1.total_cmp(b.1).then_with(||b.0.cmp(&a.0))).unwrap().0;
        Ok(Animation {
            frames:self.clean.chunks_exact(4*PIXELS).map(rgba).collect(),
            part_mask:GrayImage::from_fn(128,128,|x,y| { let i=y as usize*128+x as usize; let a=(0..10).max_by(|a,b|self.parts[a*PIXELS+i].total_cmp(&self.parts[b*PIXELS+i]).then_with(||b.cmp(a))).unwrap(); Luma([a as u8]) }),
            joints:self.joints.chunks_exact(PIXELS).map(|v|{let i=peak(v);[i%128,i/128]}).collect(),
            torso:rgba(&self.torso)
        })
    }
}
#[cfg(test)]
mod tests {
    use super::*;
    #[test] fn transparent_input_is_gray() {
        let a=preprocess_dino(&RgbaImage::from_pixel(128,128,Rgba([255,0,0,0]))).unwrap();
        assert!((a[0]-(0.5-0.485)/0.229).abs()<1e-6);
    }
    struct Mock;
    impl Denoiser for Mock {
        fn predict(&mut self,x:&[f32],_:f32,_:&[f32],a:i64,_:&[f32])->Result<Heads> {
            Ok(Heads{clean:x.iter().map(|v|v*0.2+if a==6 {0.} else {0.1}).collect(),parts:vec![],joints:vec![],torso:vec![]})
        }
    }
    #[test] fn seed_and_noise_determinism() {
        let r=vec![0.;4*PIXELS]; let c=vec![0.;TOKEN_LEN]; let n=vec![0.3;NOISE_LEN];
        let o=Options{steps:2,..Default::default()};
        let x=sample_animation_heun(&mut Mock,&r,&c,0,o,Some(&n)).unwrap().clean;
        let y=sample_animation_heun(&mut Mock,&r,&c,0,o,Some(&n)).unwrap().clean;
        assert_eq!(x,y);
    }
}
