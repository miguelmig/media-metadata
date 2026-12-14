import av.logging

# libav prints recoverable decoder complaints (e.g. "Broken file, keyframe not correctly marked",
# h264 "mmco: unref short failure") straight to stderr. They are noise for us: real failures
# still surface as exceptions from PyAV.
av.logging.set_libav_level(av.logging.FATAL)
