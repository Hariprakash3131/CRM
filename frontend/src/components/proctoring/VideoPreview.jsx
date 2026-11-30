import { forwardRef, useEffect, useRef } from 'react'

// Muted live preview of a MediaStream. Forwards the <video> so callers can grab frames.
const VideoPreview = forwardRef(function VideoPreview({ stream, label, className = '' }, ref) {
  const inner = useRef(null)
  const video = ref || inner
  useEffect(() => {
    if (video.current) video.current.srcObject = stream || null
  }, [stream, video])
  return (
    <video ref={video} autoPlay playsInline muted aria-label={label}
      className={`rounded-md bg-slate-900 object-cover ${className}`} />
  )
})

export default VideoPreview
