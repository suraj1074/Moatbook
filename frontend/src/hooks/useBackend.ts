import { useEffect, useState } from 'react'
import { api } from '../api'
import type { ModelInfo } from '../types'

const MODEL_KEY = 'model'
const STATUS_POLL_MS = 2000
const STATUS_POLL_TRIES = 10

/** The models the backend offers (and the one picked), and whether its data tools are up. */
export function useBackend() {
  const [models, setModels] = useState<ModelInfo[]>([])
  const [model, setModel] = useState<string>(() => localStorage.getItem(MODEL_KEY) ?? '')
  const [dataStatus, setDataStatus] = useState<string>('starting')

  useEffect(() => {
    api
      .models()
      .then((m) => {
        setModels(m.models)
        setModel((cur) => (m.models.some((x) => x.key === cur) ? cur : m.default))
      })
      .catch(() => undefined)
  }, [])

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

  useEffect(() => {
    if (model) localStorage.setItem(MODEL_KEY, model)
  }, [model])

  return { models, model, setModel, dataStatus }
}
