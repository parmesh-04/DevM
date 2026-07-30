import { useState, useMemo } from 'react'
import { ChevronRight, ChevronDown, FileCode2, Folder, FolderOpen } from 'lucide-react'
import useStore from '../store/useStore'

// File extension to color mapping
const LANG_COLORS = {
  py: '#3776ab',
  js: '#f7df1e',
  jsx: '#61dafb',
  ts: '#3178c6',
  tsx: '#3178c6',
  go: '#00add8',
  java: '#ed8b00',
  cpp: '#00599c',
  c: '#a8b9cc',
  rs: '#ce412b',
  rb: '#cc342d',
  php: '#777bb4',
  html: '#e34f26',
  css: '#1572b6',
  json: '#292929',
  md: '#083fa1',
  yaml: '#cb171e',
  yml: '#cb171e',
  sh: '#4eaa25',
  sql: '#e38c00',
}

function buildTree(files) {
  const root = { name: '', children: {}, files: [] }

  files.forEach((filePath) => {
    const parts = filePath.split('/')
    let current = root

    parts.forEach((part, index) => {
      if (index === parts.length - 1) {
        // File  store with full path for click handler
        current.files.push({ name: part, fullPath: filePath })
      } else {
        // Directory
        if (!current.children[part]) {
          current.children[part] = { name: part, children: {}, files: [] }
        }
        current = current.children[part]
      }
    })
  })

  return root
}

function FileTreeNode({ name, node, depth = 0, onFileClick }) {
  const [expanded, setExpanded] = useState(depth < 2)
  const dirNames = Object.keys(node.children).sort()
  const fileItems = [...node.files].sort((a, b) => a.name.localeCompare(b.name))
  const itemCount = dirNames.length + fileItems.length

  return (
    <div>
      {/* Directory header */}
      {name && (
        <button
          onClick={() => setExpanded(!expanded)}
          className="sidebar-item w-full text-left group"
          style={{ paddingLeft: `${depth * 16 + 8}px` }}
        >
          <span className="flex items-center gap-2 flex-1 min-w-0">
            {expanded ? (
              <ChevronDown className="w-3.5 h-3.5 text-white/30 flex-shrink-0" />
            ) : (
              <ChevronRight className="w-3.5 h-3.5 text-white/30 flex-shrink-0" />
            )}
            {expanded ? (
              <FolderOpen className="w-4 h-4 text-accent-cyan/60 flex-shrink-0" />
            ) : (
              <Folder className="w-4 h-4 text-accent-cyan/40 flex-shrink-0" />
            )}
            <span className="truncate text-xs">{name}</span>
          </span>
          <span className="text-[10px] text-white/20 flex-shrink-0">{itemCount}</span>
        </button>
      )}

      {/* Children */}
      {(expanded || !name) && (
        <div>
          {dirNames.map((dirName) => (
            <FileTreeNode
              key={dirName}
              name={dirName}
              node={node.children[dirName]}
              depth={name ? depth + 1 : depth}
              onFileClick={onFileClick}
            />
          ))}
          {fileItems.map(({ name: fileName, fullPath }) => {
            const ext = fileName.split('.').pop()?.toLowerCase() || ''
            const color = LANG_COLORS[ext] || '#888'

            return (
              <button
                key={fullPath}
                onClick={() => onFileClick(fullPath)}
                className="sidebar-item w-full text-left"
                style={{ paddingLeft: `${(name ? depth + 1 : depth) * 16 + 8}px` }}
                title={fullPath}
              >
                <FileCode2
                  className="w-4 h-4 flex-shrink-0"
                  style={{ color }}
                />
                <span className="truncate text-xs">{fileName}</span>
              </button>
            )
          })}
        </div>
      )}
    </div>
  )
}

function FileTree({ files = [] }) {
  const { sendMessage } = useStore()

  const tree = useMemo(() => buildTree(files), [files])

  const handleFileClick = (fullPath) => {
    sendMessage(`Explain the file ${fullPath} in detail`)
  }

  if (files.length === 0) {
    return (
      <div className="px-4 py-6 text-center">
        <p className="text-xs text-white/30">No files indexed</p>
      </div>
    )
  }

  return (
    <div className="py-1">
      <FileTreeNode node={tree} onFileClick={handleFileClick} />
    </div>
  )
}

export default FileTree

