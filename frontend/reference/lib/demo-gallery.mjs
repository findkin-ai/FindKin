export const MAX_GALLERY = 10000
export const MAX_BYTES = 20000
export const TARGET_BYTES = 15000
export const THRESHOLD = 0.2197853

export function supported(file) {
  return /\.(jpe?g|png|webp)$/i.test(file.name) && (!file.type || ['image/jpeg','image/png','image/webp'].includes(file.type))
}

// Only real model scores belong here. Do not invent scores while inference is disabled.
export function topMatches(scored, threshold = THRESHOLD) {
  return scored.filter(row => Number.isFinite(row.similarity) && row.similarity > threshold && row.similarity <= 1)
    .sort((a,b) => b.similarity-a.similarity).slice(0,10)
}

// Decode one image at a time, discard the original and retain only a small JPEG Blob.
export async function compressPhoto(file) {
  if (!supported(file) || file.size > 30 * 1024 * 1024) throw new Error('Unsupported image or image exceeds 30 MB.')
  const bitmap = await createImageBitmap(file)
  const canvas = document.createElement('canvas')
  try {
    const context = canvas.getContext('2d', {alpha:false})
    if (!context) throw new Error('Image processing is unavailable.')
    const encode = quality => new Promise((resolve,reject) => canvas.toBlob(blob => blob && blob.type === 'image/jpeg' ? resolve(blob) : reject(new Error('JPEG conversion failed.')), 'image/jpeg', quality))
    let side = Math.min(640, Math.max(bitmap.width,bitmap.height))
    for (let attempt=0;attempt<9;attempt++) {
      const scale = Math.min(1, side/Math.max(bitmap.width,bitmap.height))
      canvas.width = Math.max(1,Math.round(bitmap.width*scale)); canvas.height = Math.max(1,Math.round(bitmap.height*scale))
      context.fillStyle='#fff';context.fillRect(0,0,canvas.width,canvas.height);context.drawImage(bitmap,0,0,canvas.width,canvas.height)
      let blob=await encode(.78)
      if(blob.size>=10000 && blob.size<=20000) return blob
      let low=.18,high=.98,best=blob.size<=MAX_BYTES?blob:null
      for(let i=0;i<6;i++){
        const quality=(low+high)/2;blob=await encode(quality)
        if(blob.size<=MAX_BYTES && (!best || Math.abs(blob.size-TARGET_BYTES)<Math.abs(best.size-TARGET_BYTES)))best=blob
        if(blob.size>TARGET_BYTES)high=quality;else low=quality
        if(best&&Math.abs(best.size-TARGET_BYTES)<=1000)return best
      }
      if(best)return best
      side=Math.max(48,Math.floor(side*.7))
    }
    throw new Error('Could not compress this image to 20 KB.')
  } finally { bitmap.close();canvas.width=0;canvas.height=0 }
}
