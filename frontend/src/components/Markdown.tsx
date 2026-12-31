import { FileText } from 'lucide-react'
import ReactMarkdown, { defaultUrlTransform } from 'react-markdown'
import remarkGfm from 'remark-gfm'
import { linkCitations, parseCite } from '../lib/cite'

interface Props {
  text: string
  /** Turn [stocks/... p.N] references into clickable links (assistant messages). */
  citations?: boolean
  onCite?: (path: string, page?: number) => void
}

export function Markdown({ text, citations = false, onCite }: Props) {
  return (
    <div className="md">
      <ReactMarkdown
        remarkPlugins={[remarkGfm]}
        urlTransform={(url) => (url.startsWith('cite:') ? url : defaultUrlTransform(url))}
        components={{
          table({ children }) {
            return (
              <div className="table-wrap">
                <table>{children}</table>
              </div>
            )
          },
          a({ href, children }) {
            const cite = href ? parseCite(href) : null
            if (cite) {
              return (
                <button
                  className="cite"
                  title={cite.path}
                  onClick={() => onCite?.(cite.path, cite.page)}
                >
                  <FileText size={12} />
                  {children}
                </button>
              )
            }
            return (
              <a href={href} target="_blank" rel="noreferrer noopener">
                {children}
              </a>
            )
          },
        }}
      >
        {citations ? linkCitations(text) : text}
      </ReactMarkdown>
    </div>
  )
}
