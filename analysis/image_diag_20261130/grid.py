import sys
import cv2
import numpy as np

d = sys.argv[1]
for s in ["libero_object", "libero_spatial", "libero_goal"]:
    names = ["G", "yaw+45_clean_old", "yaw+45_clean_rwo", "yaw+45_dn3_old", "yaw+45_dn3_rw", "yaw+45_dn3_rwo",
             "yaw+45_dh30_old", "yaw+45_dh30_rwo", "pitch+20_dn3_rwo"]
    ims = []
    for n in names:
        im = cv2.imread(f"{d}/img/{s}_{n}.png")
        im = cv2.resize(im, (384, 384), interpolation=cv2.INTER_NEAREST)
        cv2.putText(im, n, (4, 18), 0, 0.6, (0, 255, 255), 2)
        ims.append(im)
    cv2.imwrite(f"{d}/grid_{s}.png", np.vstack([np.hstack(ims[i:i + 3]) for i in range(0, 9, 3)]))
