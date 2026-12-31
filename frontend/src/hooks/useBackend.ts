import { useEffect, useState } from 'react'
import { api } from '../api'

const STATUS_POLL_MS = 2000
const STATUS_POLL_TRIES = 10

/** Whether the backend's data tools are up. */
export function useBackend() {
  const [dataStatus, setDataStatus] = useState<string>('starting')

  useEffect(() => {
    // The data-tools server starts in the background; poll briefly until it is up.
    let tries = 0
    let timer: ReturnType<typeof setTimeout> | undefined
    const poll = () =>
      api
        .health()
        .then((h) => {
          setDataStatus(h.data_tools)
          if (h.data_tools === 'starting' && ++tries < STATUS_POLL_TRIES) timer = setTimeout(poll, STATUS_POLL_MS)
        })
        .catch(() => setDataStatus('unavailable: backend not reachable'))
    poll()
    return () => clearTimeout(timer)
  }, [])

  return { dataStatus }
}
