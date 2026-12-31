export function Diff({ text }: { text: string }) {
  return (
    <div className="diff">
      {text.split('\n').map((line, i) => (
        <div
          key={i}
          className={
            line.startsWith('+++') || line.startsWith('---') ? 'hunk'
              : line.startsWith('+') ? 'add'
              : line.startsWith('-') ? 'del'
              : line.startsWith('@@') ? 'hunk' : ''
          }
        >
          {line || ' '}
        </div>
      ))}
    </div>
  )
}
