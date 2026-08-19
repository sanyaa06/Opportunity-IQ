import React, { useState } from 'react';
import { FileNode } from '../types';
import { Folder, FolderOpen, FileCode, FileText, ChevronRight, ChevronDown, Lock } from 'lucide-react';

interface FileTreeProps {
  node: FileNode;
  selectedFile: FileNode | null;
  onSelectFile: (node: FileNode) => void;
  level?: number;
}

export const FileTreeItem: React.FC<FileTreeProps> = ({
  node,
  selectedFile,
  onSelectFile,
  level = 0,
}) => {
  const [isOpen, setIsOpen] = useState<boolean>(level < 2);

  const isFolder = node.type === 'folder';
  const isSelected = selectedFile?.path === node.path;

  const handleToggle = (e: React.MouseEvent) => {
    e.stopPropagation();
    if (isFolder) {
      setIsOpen(!isOpen);
    } else {
      onSelectFile(node);
    }
  };

  const getBadgeColor = (badge?: string) => {
    switch (badge) {
      case 'Agent':
        return 'bg-purple-100 text-purple-700 dark:bg-purple-950/60 dark:text-purple-300 border-purple-200 dark:border-purple-800';
      case 'Adapter':
        return 'bg-blue-100 text-blue-700 dark:bg-blue-950/60 dark:text-blue-300 border-blue-200 dark:border-blue-800';
      case 'RAG':
        return 'bg-emerald-100 text-emerald-700 dark:bg-emerald-950/60 dark:text-emerald-300 border-emerald-200 dark:border-emerald-800';
      case 'Gitignored':
        return 'bg-amber-100 text-amber-800 dark:bg-amber-950/60 dark:text-amber-300 border-amber-200 dark:border-amber-800';
      case 'Docker':
        return 'bg-cyan-100 text-cyan-800 dark:bg-cyan-950/60 dark:text-cyan-300 border-cyan-200 dark:border-cyan-800';
      case 'FastAPI':
        return 'bg-teal-100 text-teal-800 dark:bg-teal-950/60 dark:text-teal-300 border-teal-200 dark:border-teal-800';
      default:
        return 'bg-stone-100 text-stone-600 dark:bg-stone-800 dark:text-stone-300 border-stone-200 dark:border-stone-700';
    }
  };

  return (
    <div className="select-none font-mono text-sm">
      <div
        onClick={handleToggle}
        style={{ paddingLeft: `${level * 16 + 8}px` }}
        className={`flex items-center gap-2 py-1.5 px-2.5 rounded-md cursor-pointer transition-colors duration-150 ${
          isSelected
            ? 'bg-blue-50 text-blue-900 font-medium dark:bg-blue-950/70 dark:text-blue-200 border border-blue-200/60 dark:border-blue-800/80'
            : 'hover:bg-stone-100 text-stone-700 dark:text-stone-300 dark:hover:bg-stone-800/60'
        }`}
      >
        {isFolder ? (
          <>
            <span className="text-stone-400">
              {isOpen ? <ChevronDown className="w-4 h-4" /> : <ChevronRight className="w-4 h-4" />}
            </span>
            <span className="text-amber-500 dark:text-amber-400">
              {isOpen ? <FolderOpen className="w-4 h-4" /> : <Folder className="w-4 h-4" />}
            </span>
          </>
        ) : (
          <>
            <span className="w-4" />
            <span className="text-stone-500 dark:text-stone-400">
              {node.name.endsWith('.py') ? (
                <FileCode className="w-4 h-4 text-emerald-600 dark:text-emerald-400" />
              ) : node.name.includes('git') ? (
                <Lock className="w-4 h-4 text-amber-600 dark:text-amber-400" />
              ) : (
                <FileText className="w-4 h-4 text-stone-500 dark:text-stone-400" />
              )}
            </span>
          </>
        )}

        <span className="truncate flex-1">{node.name}</span>

        {node.badge && (
          <span
            className={`text-[10px] px-1.5 py-0.5 rounded border font-sans font-semibold tracking-wide ${getBadgeColor(
              node.badge
            )}`}
          >
            {node.badge}
          </span>
        )}
      </div>

      {isFolder && isOpen && node.children && (
        <div>
          {node.children.map((childNode) => (
            <FileTreeItem
              key={childNode.path}
              node={childNode}
              selectedFile={selectedFile}
              onSelectFile={onSelectFile}
              level={level + 1}
            />
          ))}
        </div>
      )}
    </div>
  );
};
