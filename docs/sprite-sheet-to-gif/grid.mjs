export function splitGrid(width,height,cols,rows,first,last){
 if(![width,height,cols,rows,first,last].every(Number.isSafeInteger)||width<1||height<1||width*height>4000000||cols<1||rows<1||cols>32||rows>32||width%cols!==0||height%rows!==0)throw new Error("Use a regular grid that divides the image exactly (up to 32 rows and columns; 4 million image pixels).");
 const w=width/cols,h=height/rows,total=cols*rows;
 if(first<1||last<first||last>total||last-first+1>120||w>512||h>512||(last-first+1)*w*h>1000000)throw new Error("Choose 1–120 frames, each no larger than 512 × 512, with at most one million selected pixels.");
 return {w,h,frames:Array.from({length:last-first+1},(_,i)=>{const n=first-1+i;return {x:n%cols*w,y:Math.floor(n/cols)*h}})};
}
