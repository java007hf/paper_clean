"""Conservative flattening for ruled paper; no text synthesis."""
import cv2
import numpy as np


def flatten_page(image, strength=1.0):
    if strength <= 0:
        return image, {'applied': False, 'lines': 0, 'message': '已保留原图'}
    height, width = image.shape[:2]
    scale = min(1.0, 1100 / width)
    small = cv2.resize(image, (round(width*scale), round(height*scale)))
    gray = cv2.cvtColor(small, cv2.COLOR_BGR2GRAY)
    h, w = gray.shape
    # Long dark strokes identify paper ruling rather than individual characters.
    shade = cv2.GaussianBlur(gray, (0, 0), 9)
    ink = ((shade.astype(float)-gray) > 9).astype(np.uint8)*255
    lines = cv2.morphologyEx(ink, cv2.MORPH_OPEN, np.ones((1, 13), np.uint8))
    xs = np.linspace(20, w-21, 39).astype(int)
    candidates = []
    for x in xs:
        score = np.mean(lines[:, max(0,x-13):min(w,x+14)] > 0, axis=1)
        rows = np.flatnonzero(score > .32)
        groups = np.split(rows, np.where(np.diff(rows)>3)[0]+1)
        candidates.append(np.array([np.mean(g) for g in groups if len(g)], dtype=float))
    center = len(xs)//2
    tracks = []
    for seed in candidates[center]:
        ys = np.full(len(xs), np.nan)
        ys[center] = seed
        for direction in (-1, 1):
            last = seed
            for j in range(center+direction, len(xs) if direction==1 else -1, direction):
                values = candidates[j]
                if len(values):
                    match = values[np.argmin(abs(values-last))]
                    if abs(match-last) < max(14, h*.009):
                        ys[j] = match
                        last = match
        valid = np.isfinite(ys)
        if valid.sum() < len(xs)*.78:
            continue
        # Smooth ruling locations while preserving the broad page curvature.
        smooth = np.interp(xs, xs[valid], ys[valid])
        smooth = cv2.GaussianBlur(smooth.reshape(1,-1), (7,1), 0).ravel()
        tracks.append(smooth)
    if len(tracks) < 4:
        return image, {'applied': False, 'lines': len(tracks), 'message': '未找到足够的连续横线，已保留原图'}
    tracks = np.array(tracks)
    tracks = tracks[np.argsort(np.median(tracks,axis=1))]
    # Reject crossings and duplicate detections rather than fold the image.
    keep = [0]
    for i in range(1,len(tracks)):
        if np.min(tracks[i]-tracks[keep[-1]]) > 9:
            keep.append(i)
    tracks = tracks[keep]
    if len(tracks)<4:
        return image, {'applied':False,'lines':len(tracks),'message':'横线检测不稳定，已保留原图'}
    targets = np.median(tracks,axis=1)
    full_x = np.arange(w)
    curves = np.array([np.interp(full_x,xs,t) for t in tracks])
    mapping = np.empty((h,w),np.float32)
    for x in range(w):
        # Extrapolate the first/last displacement to preserve all page content.
        anchors = np.r_[0,targets,h-1]
        values = np.r_[curves[0,x]-targets[0],curves[:,x],h-1+curves[-1,x]-targets[-1]]
        mapped = np.interp(np.arange(h),anchors,values)
        mapping[:,x] = np.arange(h)*(1-strength)+mapped*strength
    map_y = cv2.resize(mapping/scale,(width,height),interpolation=cv2.INTER_LINEAR)
    map_x = np.tile(np.arange(width,dtype=np.float32),(height,1))
    result = cv2.remap(image,map_x,map_y,cv2.INTER_CUBIC,borderMode=cv2.BORDER_REPLICATE)
    return result, {'applied': True, 'lines': len(tracks), 'message': '已按纸张横线展平', 'max_shift':round(float(np.max(abs(curves-targets[:,None]))/scale),1)}

