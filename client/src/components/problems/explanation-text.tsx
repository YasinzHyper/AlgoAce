const HEADING_CLASSES = {
  h3: "text-lg font-semibold mt-4 mb-2",
  h4: "text-md font-semibold mt-3 mb-2",
}

interface ExplanationTextProps {
  text: string
  // The element a line starting with "###" becomes. Without it, such a line is a paragraph.
  heading?: keyof typeof HEADING_CLASSES
  // Whether a line starting with a number and a full stop ("1.") is a list item.
  numberedItems?: boolean
}

// One part of the AI explanation on the problem page, built line by line: a heading for a
// "###" line, a list item for a "- " line (and for a numbered one, if asked), a paragraph for
// any other line that is not blank. The text is the model's reply, so it goes into the page
// as text, which React escapes, and never as markup: "List<Integer>" shows as written.
export function ExplanationText({ text, heading: Heading, numberedItems = false }: ExplanationTextProps) {
  return (
    <div>
      {text.split("\n").map((line, index) => {
        if (Heading && line.startsWith("###")) {
          return (
            <Heading key={index} className={HEADING_CLASSES[Heading]}>
              {line.replace("###", "").trim()}
            </Heading>
          )
        }
        if (line.startsWith("- ")) {
          return <li key={index} className="ml-4">{line.replace("- ", "").trim()}</li>
        }
        if (numberedItems && /^\d+\./.test(line)) {
          return <li key={index} className="ml-4">{line.trim()}</li>
        }
        if (line.trim()) {
          return <p key={index} className="my-2">{line.trim()}</p>
        }
        return null
      })}
    </div>
  )
}
