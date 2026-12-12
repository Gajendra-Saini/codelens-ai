import { useRef, useState, type DragEvent } from "react";
import { FileUp, FolderOpen, Loader2, Upload } from "lucide-react";
import { Button } from "@/components/ui/button";
import type { UploadedFilePayload } from "@/lib/api";

const IGNORED_DIRS = new Set([".git", "node_modules", "__pycache__", ".venv", "venv", "dist", "build"]);
const MAX_FILE_BYTES = 200 * 1024;

interface Props {
  loading: boolean;
  onSubmit: (projectName: string, files: UploadedFilePayload[]) => void;
  onCancel?: () => void;
}

export function FileUploadInput({ loading, onSubmit, onCancel }: Props) {
  const [projectName, setProjectName] = useState("");
  const [files, setFiles] = useState<UploadedFilePayload[]>([]);
  const [skippedCount, setSkippedCount] = useState(0);
  const [dragging, setDragging] = useState(false);
  const fileInputRef = useRef<HTMLInputElement>(null);
  const folderInputRef = useRef<HTMLInputElement>(null);

  const ingestFileList = async (list: FileList | null) => {
    if (!list || list.length === 0) return;
    const loaded: UploadedFilePayload[] = [];
    let skipped = 0;

    for (const file of Array.from(list)) {
      const rel = (file as File & { webkitRelativePath?: string }).webkitRelativePath || file.name;
      const parts = rel.split("/");
      if (parts.some((p) => IGNORED_DIRS.has(p))) {
        skipped++;
        continue;
      }
      if (file.size > MAX_FILE_BYTES) {
        skipped++;
        continue;
      }
      try {
        const content = await file.text();
        if (content.includes("\u0000")) {
          skipped++;
          continue;
        }
        loaded.push({ path: rel, content });
      } catch {
        skipped++;
      }
    }

    setFiles(loaded);
    setSkippedCount(skipped);
    if (!projectName && loaded.length > 0) {
      const firstPath = loaded[0].path;
      const folder = firstPath.includes("/") ? firstPath.split("/")[0] : "uploaded-files";
      setProjectName(folder);
    }
  };

  const onDrop = (e: DragEvent<HTMLDivElement>) => {
    e.preventDefault();
    setDragging(false);
    void ingestFileList(e.dataTransfer.files);
  };

  const handleSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    if (loading || files.length === 0) return;
    onSubmit(projectName.trim() || "uploaded-files", files);
  };

  return (
    <form onSubmit={handleSubmit} className="w-full space-y-3">
      <div
        onDragOver={(e) => {
          e.preventDefault();
          setDragging(true);
        }}
        onDragLeave={() => setDragging(false)}
        onDrop={onDrop}
        className={`panel flex flex-col items-center justify-center gap-3 border-dashed p-6 text-center transition-colors ${
          dragging ? "border-primary bg-primary/5" : "border-border"
        }`}
      >
        <Upload className="size-6 text-primary/80" />
        <div>
          <p className="text-sm font-medium">
            {files.length > 0
              ? `${files.length} ${files.length === 1 ? "file" : "files"} ready to index`
              : "Drop code files or documents here"}
          </p>
          <p className="mt-1 text-xs text-muted-foreground">
            Supports Python, JS/TS, Go, Rust, Java, Markdown, JSON, YAML, SQL, and text files
            {skippedCount > 0 ? ` (${skippedCount} binary/ignored skipped)` : ""}
          </p>
        </div>

        <div className="flex flex-wrap items-center justify-center gap-2">
          <Button
            type="button"
            variant="outline"
            size="sm"
            onClick={() => fileInputRef.current?.click()}
            disabled={loading}
          >
            <FileUp className="size-3.5" /> Choose Files
          </Button>
          <Button
            type="button"
            variant="outline"
            size="sm"
            onClick={() => folderInputRef.current?.click()}
            disabled={loading}
          >
            <FolderOpen className="size-3.5" /> Choose Folder
          </Button>
        </div>

        <input
          ref={fileInputRef}
          type="file"
          multiple
          className="hidden"
          onChange={(e) => void ingestFileList(e.target.files)}
        />
        <input
          ref={folderInputRef}
          type="file"
          multiple
          // @ts-expect-error webkitdirectory is supported in Chromium/Safari/Firefox
          webkitdirectory=""
          className="hidden"
          onChange={(e) => void ingestFileList(e.target.files)}
        />
      </div>

      <div className="panel flex flex-col gap-2 p-2 sm:flex-row sm:items-center">
        <input
          type="text"
          value={projectName}
          onChange={(e) => setProjectName(e.target.value)}
          placeholder="Project name (e.g. my-service)"
          disabled={loading}
          className="h-10 min-w-0 flex-1 bg-transparent px-3 text-sm outline-none placeholder:text-muted-foreground/60"
        />
        <div className="flex items-center gap-1.5">
          {onCancel && (
            <Button type="button" variant="ghost" onClick={onCancel} disabled={loading}>
              Cancel
            </Button>
          )}
          <Button type="submit" disabled={loading || files.length === 0} className="h-10 px-4">
            {loading ? <Loader2 className="size-4 animate-spin" /> : null}
            Index & Ask
          </Button>
        </div>
      </div>
    </form>
  );
}
