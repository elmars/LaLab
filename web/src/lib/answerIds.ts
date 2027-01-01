/** The same recording sent again after a lost connection keeps its id, so that it counts only once. */
export function createAnswerIds(newId: () => string = () => crypto.randomUUID()) {
  let last: Blob | null = null
  let id = ''
  return (recording: Blob) => {
    if (recording !== last) id = newId()
    last = recording
    return id
  }
}
