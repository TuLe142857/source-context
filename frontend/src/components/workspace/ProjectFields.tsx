import { Input } from '@/components/ui/input';
import { Label } from '@/components/ui/label';
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from '@/components/ui/select';
import { SOURCE_LANGUAGES, type SourceLanguage } from '@/api/types/project';

interface ProjectFieldsProps {
  idPrefix: string;
  path: string;
  language: SourceLanguage;
  onPathChange: (path: string) => void;
  onLanguageChange: (language: SourceLanguage) => void;
}

/** Path + language inputs shared by the add/edit project forms. */
export function ProjectFields({ idPrefix, path, language, onPathChange, onLanguageChange }: ProjectFieldsProps) {
  return (
    <>
      <div className="space-y-1.5">
        <Label htmlFor={`${idPrefix}-path`}>Đường dẫn</Label>
        <Input
          id={`${idPrefix}-path`}
          value={path}
          onChange={(e) => onPathChange(e.target.value)}
          placeholder="Để trống = gốc repository, ví dụ backend/"
        />
        <p className="text-xs text-muted-foreground">
          Tính từ gốc repository. Server tự chuẩn hoá, ví dụ "/backend" thành "backend/".
        </p>
      </div>
      <div className="space-y-1.5">
        <Label>Ngôn ngữ</Label>
        <Select value={language} onValueChange={(v) => onLanguageChange(v as SourceLanguage)}>
          <SelectTrigger className="w-full">
            <SelectValue />
          </SelectTrigger>
          <SelectContent>
            {SOURCE_LANGUAGES.map((lang) => (
              <SelectItem key={lang} value={lang}>
                {lang}
              </SelectItem>
            ))}
          </SelectContent>
        </Select>
      </div>
    </>
  );
}
