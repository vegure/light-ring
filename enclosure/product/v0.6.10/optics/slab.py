"""Normal-incidence transport through a plane-parallel coupon, with no lateral edge."""
import numpy as np


def coupon(thickness, params, *, samples=400000, seed=304119):
    """Return transmitted, reflected, absorbed, within 30 degrees, and unscattered."""
    rng = np.random.default_rng(seed)
    n, mus, mua, g = (params[k] for k in ("index", "mus", "mua", "g"))
    r0 = ((n-1)/(n+1))**2
    reflected = int(np.count_nonzero(rng.random(samples) < r0))
    transmitted = absorbed = cone = ballistic = 0
    z = np.zeros(samples-reflected)
    dz = np.ones_like(z)
    scattered = np.zeros_like(z, dtype=bool)
    for _ in range(2048):
        if not len(z):
            break
        distance = (np.where(dz > 0, thickness, 0.)-z) / dz
        bulk = rng.exponential(1/(mus+mua), len(z)) if mus+mua else np.full_like(z, np.inf)
        hit = bulk >= distance
        z += dz*np.minimum(distance, bulk)
        ci = np.abs(dz)
        ct = np.sqrt(np.maximum(0, 1-n*n*(1-ci*ci)))
        fresnel = .5*(((n*ci-ct)/(n*ci+ct))**2+((ci-n*ct)/(ci+n*ct))**2)
        exit_ = hit & (rng.random(len(z)) >= fresnel)
        forward = exit_ & (dz > 0)
        transmitted += int(forward.sum())
        cone += int((forward & (ct >= np.sqrt(.75))).sum())
        ballistic += int((forward & ~scattered).sum())
        reflected += int((exit_ & (dz < 0)).sum())
        dz[hit] *= -1
        absorb = ~hit & (rng.random(len(z))*(mus+mua) < mua)
        absorbed += int(absorb.sum())
        scatter = ~hit & ~absorb
        scattered |= scatter
        # Projection of an HG direction onto the fixed coupon normal.
        u = rng.random(scatter.sum())
        c = (1+g*g-((1-g*g)/(1-g+2*g*u))**2)/(2*g) if g else 2*u-1
        old = dz[scatter]
        dz[scatter] = np.clip(c*old + np.sqrt(np.maximum(0, (1-c*c)*(1-old*old))) *
                              np.cos(2*np.pi*rng.random(len(c))), -1, 1)
        keep = ~(absorb | exit_)
        z, dz, scattered = np.clip(z[keep], 0, thickness), dz[keep], scattered[keep]
    if transmitted + reflected + absorbed != samples:
        raise ValueError("Coupon balance")
    one_pass = np.exp(-thickness*(mus+mua))
    direct = (1-r0)**2*one_pass/(1-(r0*one_pass)**2)
    if abs(ballistic/samples-direct) > 6*np.sqrt(direct*(1-direct)/samples)+1/samples:
        raise ValueError("Direct transmission outside analytic check")
    return [samples, transmitted, reflected, absorbed, cone, ballistic, 100*direct]
