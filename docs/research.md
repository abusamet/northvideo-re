# Research notes

Video reverse engineering = understanding how a video was made: container structure (ISO-BMFF boxes, EBML, RIFF), codec/GOP structure, scene cuts, color, motion, loudness. Tools like ffprobe/MediaInfo read metadata; scene detection uses frame differences; perceptual hashing (dHash) finds near-duplicates. NorthVideo RE implements these in dependency-free Python for education and own-content analysis. It does not decrypt DRM, bypass copy protection, or download protected content — those are out of scope by design.
