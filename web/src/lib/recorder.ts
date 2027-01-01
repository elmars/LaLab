// Records what somebody says. The microphone is open only while it is needed.

import { silence } from './player'

export type MicrophoneFailure = 'denied' | 'missing' | 'unsupported'

export class MicrophoneError extends Error {
  constructor(readonly kind: MicrophoneFailure) {
    super(kind)
  }
}

export interface Take {
  stop: () => void
  /** The recording, once it was stopped or the time is up. */
  result: Promise<Blob>
}

// Safari's own format first. The server understands both.
const FORMATS = ['audio/mp4', 'audio/webm;codecs=opus']

/** Tells iOS what the sound is for. Without this it plays quietly, and not at all with the silent switch on. */
function useSound(type: 'playback' | 'play-and-record') {
  const session = (navigator as { audioSession?: { type: string } }).audioSession
  if (session) session.type = type
}

export async function record(longest: number): Promise<Take> {
  if (!navigator.mediaDevices?.getUserMedia || typeof MediaRecorder === 'undefined') {
    throw new MicrophoneError('unsupported')
  }
  silence()
  useSound('play-and-record')
  let stream: MediaStream
  try {
    stream = await navigator.mediaDevices.getUserMedia({ audio: true })
  } catch (error) {
    useSound('playback')
    const name = error instanceof DOMException ? error.name : ''
    throw new MicrophoneError(name === 'NotFoundError' ? 'missing' : 'denied')
  }
  const mimeType = FORMATS.find((format) => MediaRecorder.isTypeSupported(format))
  const recorder = new MediaRecorder(stream, mimeType ? { mimeType } : undefined)
  const parts: Blob[] = []
  const stop = () => {
    if (recorder.state !== 'inactive') recorder.stop()
  }
  const limit = setTimeout(stop, longest)
  const result = new Promise<Blob>((resolve) => {
    recorder.ondataavailable = ({ data }) => parts.push(data)
    recorder.onstop = () => {
      clearTimeout(limit)
      for (const track of stream.getTracks()) track.stop()
      useSound('playback')
      resolve(new Blob(parts, { type: recorder.mimeType }))
    }
    // A call or an unplugged headset ends the track, not the recorder.
    for (const track of stream.getTracks()) track.onended = stop
  })
  recorder.start()
  return { stop, result }
}
