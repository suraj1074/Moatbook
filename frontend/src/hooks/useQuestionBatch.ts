import { useEffect, useRef, useState } from 'react'
import { uid } from '../lib/chatState'
import type { Chip } from '../types'

/**
 * Passages the user selected in documents, each with a question, collected while reading and sent to the AI together.
 * `batch` is the hand-over to the chat: it is set when the user sends, and cleared once the chat has taken it.
 */
export function useQuestionBatch(activeStock: string | null, showChat: () => void) {
  const [questions, setQuestions] = useState<Chip[]>([])
  const [batch, setBatch] = useState<{ n: number; chips: Chip[] } | null>(null)
  const counter = useRef(0)

  // A different company has its own questions.
  useEffect(() => {
    setQuestions([])
  }, [activeStock])

  const add = (chip: Omit<Chip, 'id'>) => setQuestions((prev) => [...prev, { ...chip, id: uid() }])
  const remove = (id: string) => setQuestions((prev) => prev.filter((q) => q.id !== id))
  const send = () => {
    if (questions.length === 0) return
    showChat()
    setBatch({ n: ++counter.current, chips: questions })
  }
  /** the chat accepted the questions */
  const sent = () => {
    setQuestions([])
    setBatch(null)
  }
  /** the chat was busy; the questions stay for another try */
  const rejected = () => setBatch(null)

  return { questions, batch, add, remove, send, sent, rejected }
}
