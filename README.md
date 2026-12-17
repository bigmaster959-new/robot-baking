# One Image: A Friendly Robot Trying to Bake Bread

[![make.fun competition](https://make.fun/badge/u-bryanphan-one-image-a-friendly-robot-trying-to-bake-febbcbef.svg)](https://make.fun/bounty/u-bryanphan-one-image-a-friendly-robot-trying-to-bake-febbcbef)
[![rank](https://make.fun/badge/u-bryanphan-one-image-a-friendly-robot-trying-to-bake-febbcbef/bigmaster959-new/robot-baking/rank.svg)](https://make.fun/bounty/u-bryanphan-one-image-a-friendly-robot-trying-to-bake-febbcbef)
[![reward](https://make.fun/badge/u-bryanphan-one-image-a-friendly-robot-trying-to-bake-febbcbef/bigmaster959-new/robot-baking/reward.svg)](https://make.fun/bounty/u-bryanphan-one-image-a-friendly-robot-trying-to-bake-febbcbef)

A tiny, earnest kitchen robot, dusted head-to-toe in flour and beaming
with pride, holds up a hilariously lopsided sourdough loaf: one end
has ballooned into a golden dome, the other droops downhill like a
tired sock, and the scoring slash wandered off course on the way.
Its chef hat has been knocked sideways by the effort. It has never
been prouder of anything.

The picture is drawn entirely with the Python standard library: a
small supersampling rasteriser (span fills, ellipses, polygons,
capsules) renders the scene at twice the final size, box-downsamples
it for soft anti-aliased edges, and a hand-rolled PNG encoder
(`zlib` + `struct`) writes the result. No imaging library is needed,
so it runs anywhere `python3` does.

Run `python3 main.py`; it writes the 1024x1024 entry to
`/output/entry.png`.
