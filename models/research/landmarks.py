"""Offline landmark estimates for volunteer measurements only. No case or identity decisions."""
from itertools import combinations
from functools import lru_cache

import cv2
import numpy as np
from app import core


def uncertain():
    raise core.Problem("ALIGNMENT_UNCERTAIN","Use a clear, front-facing photograph with both eyes visible.")


@lru_cache(maxsize=1)
def eye_detector():
    model = cv2.CascadeClassifier(cv2.data.haarcascades+"haarcascade_eye.xml")
    if model.empty():
        raise core.Problem("PROCESSING_UNAVAILABLE","Installed eye detector unavailable.")
    return model


def eyes(gray):
    boxes = eye_detector().detectMultiScale(gray[:155],1.06,4,minSize=(28,28),maxSize=(93,93))
    points = []
    for x,y,w,h in boxes:
        # Refine the detected eye using dark iris pixels in the central window.
        a,b = x+w//4, y+h//3
        patch = gray[b:y+3*h//4,a:x+3*w//4].astype(float)
        weights = np.maximum(np.percentile(patch,24)-patch,0)
        moment = cv2.moments(weights)
        if moment["m00"]>0:
            points.append(np.array([a+moment["m10"]/moment["m00"],b+moment["m01"]/moment["m00"]]))
    pairs=[]
    for left,right in combinations(sorted(points,key=lambda p:p[0]),2):
        dx,dy=right-left
        if 49<dx<143 and abs(dy)<dx*0.35 and 48<min(left[1],right[1]) and max(left[1],right[1])<137:
            pairs.append((dx-abs(dy),left,right))
    if not pairs:
        uncertain()
    return max(pairs,key=lambda part:part[0])[1:]


def peak(field, x0,x1,y0,y1):
    roi=field[y0:y1,x0:x1]
    if not roi.size or not np.isfinite(roi).all() or np.ptp(roi)<2:
        uncertain()
    y,x=np.unravel_index(roi.argmax(),roi.shape)
    return int(x+x0),int(y+y0)


def estimate(photo, box):
    """Measure eyes, nose tip and two lip corners, then map back to source coordinates."""
    left,top,right,bottom=box
    face=cv2.resize(np.asarray(photo)[top:bottom,left:right],(256,256),interpolation=cv2.INTER_LINEAR)
    gray=cv2.cvtColor(face,cv2.COLOR_RGB2GRAY)
    a,b=eyes(gray)
    # Normalize roll and scale for feature measurement only. The adapter aligns original pixels.
    mid=(a+b)/2
    delta=b-a
    angle=np.degrees(np.arctan2(delta[1],delta[0]))
    transform=cv2.getRotationMatrix2D(tuple(mid),angle,80/np.linalg.norm(delta))
    transform[:,2]+=np.array([128,84])-mid
    upright=cv2.warpAffine(face,transform,(256,256),borderMode=cv2.BORDER_REPLICATE)
    lum=cv2.cvtColor(upright,cv2.COLOR_RGB2GRAY).astype(np.float32)
    blur=cv2.GaussianBlur(lum,(0,0),1.3)
    dark=cv2.GaussianBlur(lum,(0,0),8)-blur
    # Look for the contiguous dark lip seam and red chroma, then localize its ends.
    r,g,_=cv2.split(upright.astype(np.float32))
    chroma=r-g
    line=dark + 0.55*(chroma-cv2.GaussianBlur(chroma,(0,0),11))
    band=cv2.GaussianBlur(line,(0,0),13,sigmaY=1.7)
    mx,my=peak(band,80,177,153,206)
    if band[my,mx]<3:
        uncertain()
    trace=cv2.GaussianBlur(line,(0,0),2.1)
    ridge=trace[my-9:my+10].max(axis=0)
    strong=ridge>max(3.0,float(band[my,mx])*0.38)
    indices=np.flatnonzero(strong)
    if not len(indices):
        uncertain()
    runs=np.split(indices,np.flatnonzero(np.diff(indices)>8)+1)
    runs=[span for span in runs if span[0]-4<=mx<=span[-1]+4 and 31<=np.ptp(span)<=107]
    if len(runs)!=1:
        uncertain()
    corners=[]
    for x in [int(runs[0][0]),int(runs[0][-1])]:
        corners.append(peak(trace,max(0,x-4),min(256,x+5),my-9,my+10))
    cx=(corners[0][0]+corners[1][0])//2
    if abs(cx-128)>45 or abs(corners[0][1]-corners[1][1])>19:
        uncertain()
    # Locate the nostril shadow and the highlight immediately above it.
    nose_band=cv2.GaussianBlur(dark,(0,0),8,sigmaY=1.7)
    nx,ny=peak(nose_band,max(50,cx-30),min(206,cx+31),113,min(159,my-13))
    if nose_band[ny,nx]<2:
        uncertain()
    bright=blur-cv2.GaussianBlur(lum,(0,0),12)
    tip=peak(bright,nx-12,nx+13,ny-19,ny-2)
    if tip[1]<=96 or my-tip[1]<18:
        uncertain()
    back=cv2.invertAffineTransform(transform)
    lower=cv2.transform(np.array([[tip,*corners]],dtype=np.float64),back)[0]
    coords=np.vstack((a,b,lower))
    if not np.isfinite(coords).all() or np.any(coords<1) or np.any(coords>254):
        uncertain()
    return (coords*np.array([right-left,bottom-top])/256+[left,top]).tolist()
