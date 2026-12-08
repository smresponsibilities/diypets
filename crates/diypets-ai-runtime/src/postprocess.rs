use image::{RgbaImage,Rgba};
use std::collections::BTreeSet;
#[derive(Clone,Copy,Debug,PartialEq,Eq)]
pub struct Grid { pub scale:u32, pub x:u32, pub y:u32 }
fn canonical(p:&Rgba<u8>)->[u8;4] { if p[3]==0 {[0;4]} else {p.0} }
pub fn detect_grid(im:&RgbaImage)->Grid {
    let mut best=Grid{scale:1,x:0,y:0};
    for s in 2..=4 { for oy in 0..s { for ox in 0..s {
        let mut edges=0; let mut bad=0;
        for (x,y,p) in im.enumerate_pixels() {
            if x>0 && canonical(p)!=canonical(im.get_pixel(x-1,y)) { edges+=1; if x%s!=ox {bad+=1;} }
            if y>0 && canonical(p)!=canonical(im.get_pixel(x,y-1)) { edges+=1; if y%s!=oy {bad+=1;} }
        }
        if edges>=8 && bad==0 { best=Grid{scale:s,x:ox,y:oy}; }
    }}}
    best
}
pub fn palette(reference:&RgbaImage)->Vec<[u8;3]> {
    reference.pixels().filter(|p|p[3]>0).map(|p|[p[0],p[1],p[2]]).collect::<BTreeSet<_>>().into_iter().collect()
}
pub fn lock_palette(im:&mut RgbaImage,palette:&[[u8;3]]) {
    if palette.is_empty(){return;}
    for p in im.pixels_mut() { if p[3]>0 {
        let nearest=palette.iter().min_by_key(|c| (0..3).map(|i|{let d=p[i] as i32-c[i] as i32;d*d}).sum::<i32>()).unwrap();
        p.0[..3].copy_from_slice(nearest);
    }}
}
// Quantize only whole native cells. No fractional resize, flood fill or
// topology-based deletion. Resolve ties deterministically in RGBA order.
pub fn lock_grid(im:&mut RgbaImage,grid:Grid) {
    let s=grid.scale as i32;
    if s<=1{return;}
    let mut by=grid.y as i32-s;
    while by<im.height() as i32 {
        let mut bx=grid.x as i32-s;
        while bx<im.width() as i32 {
            let mut counts=std::collections::BTreeMap::<[u8;4],usize>::new();
            for y in by.max(0)..(by+s).min(im.height() as i32) {
                for x in bx.max(0)..(bx+s).min(im.width() as i32) {
                    let p=im.get_pixel(x as u32,y as u32);
                    let c=if p[3]<128 {[0;4]} else {[p[0],p[1],p[2],255]};
                    *counts.entry(c).or_default()+=1;
                }
            }
            if let Some((c,_))=counts.into_iter().max_by(|a,b|a.1.cmp(&b.1).then_with(||b.0.cmp(&a.0))) {
                for y in by.max(0)..(by+s).min(im.height() as i32) {
                    for x in bx.max(0)..(bx+s).min(im.width() as i32) {
                        im.put_pixel(x as u32,y as u32,Rgba(c));
                    }
                }
            }
            bx+=s;
        }
        by+=s;
    }
}
fn dark(p:&Rgba<u8>)->bool { 299*u32::from(p[0])+587*u32::from(p[1])+114*u32::from(p[2]) < 85000 }
fn boundary(im:&RgbaImage,x:u32,y:u32,s:i32)->bool {
    [(s,0),(-s,0),(0,s),(0,-s)].iter().any(|&(dx,dy)|{
        let (a,b)=(x as i32+dx,y as i32+dy);
        a<0 || b<0 || a>=im.width() as i32 || b>=im.height() as i32 || im.get_pixel(a as u32,b as u32)[3]<128
    })
}
// Only apply a one-native-pixel dark inner contour if the input actually
// uses a predominantly dark outer contour. Never add foreground outside
// the predicted silhouette.
pub fn lock_outline(im:&mut RgbaImage,reference:&RgbaImage,grid:Grid) {
    let s=grid.scale as i32;
    let mut count=0; let mut ink=std::collections::BTreeMap::<[u8;4],usize>::new();
    for (x,y,p) in reference.enumerate_pixels() {
        if p[3]>=128 && boundary(reference,x,y,s) {
            count+=1;
            if dark(p) { *ink.entry([p[0],p[1],p[2],255]).or_default()+=1; }
        }
    }
    let ink_count:usize=ink.values().sum();
    let color=if count>0 && ink_count*5>=count*3 {
        ink.into_iter().max_by(|a,b|a.1.cmp(&b.1).then_with(||b.0.cmp(&a.0))).map(|(c,_)|c)
    } else {None};
    for p in im.pixels_mut() { if p[3]<128 {*p=Rgba([0;4]);}else{p[3]=255;} }
    lock_grid(im,grid);
    if let Some(c)=color {
        let old=im.clone();
        for (x,y,p) in im.enumerate_pixels_mut() {
            if p[3]>0 && boundary(&old,x,y,s) {*p=Rgba(c);}
        }
    }
}
pub fn baseline(im:&RgbaImage)->Option<u32> { im.enumerate_pixels().filter(|(_,_,p)|p[3]>=128).map(|(_,y,_)|y).max() }
pub fn lock_baseline(im:&mut RgbaImage,ref_y:u32,grid:Grid) {
    let Some(y)=baseline(im) else{return;};
    let dy=ref_y as i32-y as i32;
    if dy.abs()!=1 || grid.scale!=1 {return;}
    if im.enumerate_pixels().any(|(_,y,p)|p[3]>0 && !(0..im.height() as i32).contains(&(y as i32+dy))){return;}
    let old=im.clone();
    *im=RgbaImage::from_fn(old.width(),old.height(),|x,y|{let sy=y as i32-dy;if (0..old.height() as i32).contains(&sy){*old.get_pixel(x,sy as u32)}else{Rgba([0;4])}});
}
#[cfg(test)]
mod tests {
    use super::*;
    #[test] fn exact_grid() {
        let i=RgbaImage::from_fn(128,128,|x,y|if (4..124).contains(&x)&&(4..124).contains(&y){Rgba([(x/4%2) as u8*255,0,0,255])}else{Rgba([0;4])});
        assert_eq!(detect_grid(&i).scale,4);
        let mut noisy=i.clone(); noisy.put_pixel(5,5,Rgba([12,13,14,255]));
        lock_grid(&mut noisy,detect_grid(&i)); assert_eq!(noisy,i);
    }
}
