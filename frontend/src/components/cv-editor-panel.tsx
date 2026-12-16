import { useState, type KeyboardEvent, type ReactNode } from "react";
import {
  AlertTriangle,
  CheckCircle2,
  ChevronDown,
  CircleAlert,
  Loader2,
  Plus,
  RefreshCw,
  RotateCcw,
  Trash2,
  X,
} from "lucide-react";

import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import {
  Collapsible,
  CollapsibleContent,
  CollapsibleTrigger,
} from "@/components/ui/collapsible";
import { Switch } from "@/components/ui/switch";
import { Textarea } from "@/components/ui/textarea";
import {
  MAX_EXPERIENCE_BULLETS,
  MAX_PROJECT_BULLETS,
  MAX_SKILL_ITEMS,
  MAX_SUMMARY_CHARS,
  MAX_SUMMARY_LINES,
  MIN_EXPERIENCE_BULLETS,
  bulletText,
  newBullet,
  summaryStats,
  withBulletText,
} from "@/lib/cv-draft";
import { cn } from "@/lib/utils";
import type {
  CvBullet,
  CvResult,
  CvSectionKey,
  TailoredCvData,
} from "@/types/cv-agent";

interface CvEditorPanelProps {
  draft: TailoredCvData;
  onDraftChange: (next: TailoredCvData) => void;
  sections: CvSectionKey[];
  issues: string[];
  isRendering: boolean;
  dirty: boolean;
  autoApply: boolean;
  onAutoApplyChange: (value: boolean) => void;
  onApply: () => void;
  onRevert: () => void;
  onClose: () => void;
  result: CvResult | null;
  renderError: string | null;
}

const INPUT_CLASS =
  "h-8 w-full rounded-md border border-input bg-background px-2.5 text-xs text-foreground transition-colors outline-none placeholder:text-muted-foreground/70 focus-visible:border-ring focus-visible:ring-2 focus-visible:ring-ring/15 disabled:opacity-50";

const TEXTAREA_CLASS =
  "scroll-slim min-h-[60px] rounded-md border border-input bg-background px-2.5 py-2 text-xs leading-relaxed text-foreground shadow-none placeholder:text-muted-foreground/75 focus-visible:border-ring focus-visible:ring-2 focus-visible:ring-ring/15 disabled:opacity-50";

const LABEL_CLASS = "mb-1 block text-[11px] font-medium text-muted-foreground";

function replaceAt<T>(items: T[], index: number, value: T): T[] {
  return items.map((item, idx) => (idx === index ? value : item));
}

function removeAt<T>(items: T[], index: number): T[] {
  return items.filter((_, idx) => idx !== index);
}

interface EditorSectionProps {
  title: string;
  countLabel?: string;
  open: boolean;
  onOpenChange: (open: boolean) => void;
  children: ReactNode;
}

function EditorSection({
  title,
  countLabel,
  open,
  onOpenChange,
  children,
}: EditorSectionProps) {
  return (
    <Collapsible
      open={open}
      onOpenChange={onOpenChange}
      className="rounded-lg border border-border bg-background"
    >
      <CollapsibleTrigger asChild>
        <button
          type="button"
          className="flex w-full items-center justify-between gap-2 px-3 py-2.5 text-left transition-colors hover:bg-muted/50"
        >
          <span className="flex items-center gap-2 text-xs font-medium text-foreground">
            <span>{title}</span>
            {countLabel && (
              <span className="font-mono text-[11px] font-normal text-muted-foreground">
                {countLabel}
              </span>
            )}
          </span>
          <ChevronDown
            className={cn(
              "size-3.5 shrink-0 text-muted-foreground transition-transform duration-200",
              open && "rotate-180",
            )}
          />
        </button>
      </CollapsibleTrigger>
      <CollapsibleContent className="space-y-3 border-t border-border p-3">
        {children}
      </CollapsibleContent>
    </Collapsible>
  );
}

interface FieldProps {
  id: string;
  label: string;
  value: string;
  onChange: (value: string) => void;
  placeholder?: string;
  disabled?: boolean;
}

function Field({
  id,
  label,
  value,
  onChange,
  placeholder,
  disabled,
}: FieldProps) {
  return (
    <div>
      <label htmlFor={id} className={LABEL_CLASS}>
        {label}
      </label>
      <input
        id={id}
        type="text"
        value={value}
        onChange={(event) => onChange(event.target.value)}
        placeholder={placeholder}
        disabled={disabled}
        className={INPUT_CLASS}
      />
    </div>
  );
}

interface BulletsEditorProps {
  idPrefix: string;
  bullets: CvBullet[];
  minBullets: number;
  maxBullets: number;
  disabled: boolean;
  onChange: (next: CvBullet[]) => void;
}

function BulletsEditor({
  idPrefix,
  bullets,
  minBullets,
  maxBullets,
  disabled,
  onChange,
}: BulletsEditorProps) {
  return (
    <div className="space-y-2 border-t border-border pt-2.5">
      <div className="flex items-center justify-between gap-2">
        <span className="text-[11px] font-medium text-muted-foreground">
          Bullets ({bullets.length}/{maxBullets})
        </span>
        <Button
          type="button"
          variant="outline"
          size="sm"
          disabled={disabled || bullets.length >= maxBullets}
          onClick={() => onChange([...bullets, newBullet()])}
          className="btn-press h-6 gap-1 rounded-md px-2 text-[11px]"
        >
          <Plus className="size-3" />
          Agregar bullet
        </Button>
      </div>

      <div className="space-y-2">
        {bullets.map((bullet, bIdx) => {
          const inputId = `${idPrefix}-bullet-${bIdx}`;
          const canRemove = bullets.length > minBullets;
          return (
            <div key={inputId} className="flex items-start gap-1.5">
              <div className="min-w-0 flex-1">
                <label htmlFor={inputId} className="sr-only">
                  Bullet {bIdx + 1}
                </label>
                <Textarea
                  id={inputId}
                  value={bulletText(bullet)}
                  onChange={(event) =>
                    onChange(
                      replaceAt(
                        bullets,
                        bIdx,
                        withBulletText(bullet, event.target.value),
                      ),
                    )
                  }
                  rows={2}
                  disabled={disabled}
                  placeholder={`Detalle #${bIdx + 1}…`}
                  className={TEXTAREA_CLASS}
                />
              </div>
              <Button
                type="button"
                variant="ghost"
                size="icon"
                disabled={disabled || !canRemove}
                onClick={() => onChange(removeAt(bullets, bIdx))}
                aria-label={`Quitar bullet ${bIdx + 1}`}
                title={
                  canRemove
                    ? "Quitar bullet"
                    : `Mínimo ${minBullets} ${minBullets === 1 ? "bullet" : "bullets"}`
                }
                className="mt-0.5 size-7 shrink-0 rounded-md text-muted-foreground hover:text-destructive"
              >
                <Trash2 className="size-3.5" />
              </Button>
            </div>
          );
        })}
      </div>
    </div>
  );
}

export function CvEditorPanel({
  draft,
  onDraftChange,
  sections,
  issues,
  isRendering,
  dirty,
  autoApply,
  onAutoApplyChange,
  onApply,
  onRevert,
  onClose,
  result,
  renderError,
}: CvEditorPanelProps) {
  const [openSections, setOpenSections] = useState<Record<CvSectionKey, boolean>>(
    {
      summary: true,
      experience: true,
      projects: true,
      skills: true,
      education: false,
      certifications: false,
      languages: false,
      references: false,
    },
  );

  const enabledSections = new Set<CvSectionKey>(sections);
  const { chars: summaryChars, lines: summaryLines } = summaryStats(
    draft.summary,
  );
  const failedChecks = result?.checks.filter((check) => !check.passed) ?? [];
  const manualEdit = result?.manual_edit ?? null;

  const setSectionOpen = (key: CvSectionKey, open: boolean) => {
    setOpenSections((prev) => ({ ...prev, [key]: open }));
  };

  const handlePanelKeyDown = (event: KeyboardEvent<HTMLElement>) => {
    if ((event.metaKey || event.ctrlKey) && event.key.toLowerCase() === "s") {
      event.preventDefault();
      if (!isRendering && dirty && issues.length === 0) {
        onApply();
      }
    }
  };

  const statusBadge = isRendering
    ? {
        label: "Recompilando…",
        className: "border-warning/30 bg-warning-soft text-warning",
        spinning: true,
      }
    : dirty
      ? {
          label: "Cambios sin aplicar",
          className: "border-warning/30 bg-warning-soft text-warning",
          spinning: false,
        }
      : {
          label: "PDF actualizado",
          className: "border-success/25 bg-success-soft text-success",
          spinning: false,
        };

  return (
    <section
      onKeyDown={handlePanelKeyDown}
      className="flex min-h-0 flex-col bg-card lg:h-full lg:overflow-hidden lg:border-r lg:border-border"
      aria-label="Editor del CV"
    >
      {/* Header */}
      <div className="shrink-0 space-y-2.5 border-b border-border px-4 py-3 sm:px-5">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div className="flex min-w-0 items-center gap-2">
            <h2 className="text-sm font-semibold text-foreground">
              Editor del CV
            </h2>
            <Badge
              variant="outline"
              className={cn(
                "gap-1 rounded-md px-2 py-0 text-[11px] font-medium",
                statusBadge.className,
              )}
            >
              {statusBadge.spinning ? (
                <Loader2 className="size-3 animate-spin" />
              ) : (
                !dirty && <CheckCircle2 className="size-3" />
              )}
              {statusBadge.label}
            </Badge>
          </div>

          <Button
            type="button"
            variant="ghost"
            size="sm"
            onClick={onClose}
            className="btn-press h-7 gap-1 rounded-md px-2 text-xs text-muted-foreground hover:text-foreground"
          >
            <X className="size-3.5" />
            Cerrar editor
          </Button>
        </div>

        <div className="flex flex-wrap items-center justify-between gap-2">
          <div className="flex items-center gap-2">
            <Switch
              id="cv-editor-auto-apply"
              size="sm"
              checked={autoApply}
              onCheckedChange={onAutoApplyChange}
            />
            <label
              htmlFor="cv-editor-auto-apply"
              className="cursor-pointer text-xs text-foreground"
            >
              Recompilar automáticamente
            </label>
          </div>

          <div className="flex flex-wrap items-center gap-1.5">
            <Button
              type="button"
              variant="outline"
              size="sm"
              disabled={!dirty || isRendering}
              onClick={onRevert}
              className="btn-press h-7 gap-1 rounded-md px-2.5 text-xs"
            >
              <RotateCcw className="size-3" />
              Descartar cambios
            </Button>
            <Button
              type="button"
              size="sm"
              disabled={issues.length > 0 || isRendering || !dirty}
              onClick={onApply}
              className="btn-press h-7 gap-1.5 rounded-md bg-primary px-2.5 text-xs font-medium text-primary-foreground hover:bg-primary/90"
            >
              {isRendering ? (
                <Loader2 className="size-3 animate-spin" />
              ) : (
                <RefreshCw className="size-3" />
              )}
              Recompilar PDF
            </Button>
          </div>
        </div>

        <div className="flex flex-wrap items-center justify-between gap-2 text-[11px] text-muted-foreground">
          <span>Las ediciones no usan el LLM ni consumen tokens.</span>
          <span className="font-mono">⌘/Ctrl + S</span>
        </div>
      </div>

      {/* Scrollable editor workspace */}
      <div className="scroll-slim flex min-h-0 flex-1 flex-col gap-3 overflow-y-auto px-4 py-3.5 sm:px-5">
        {issues.length > 0 && (
          <Alert
            variant="destructive"
            className="animate-enter rounded-lg border-destructive/25 bg-destructive-soft text-foreground"
          >
            <CircleAlert className="size-4 text-destructive" />
            <AlertTitle className="text-xs font-semibold">
              Corregí estos puntos antes de recompilar
            </AlertTitle>
            <AlertDescription className="mt-1 text-xs text-foreground/90">
              <ul className="list-disc space-y-0.5 pl-4">
                {issues.map((issue) => (
                  <li key={issue}>{issue}</li>
                ))}
              </ul>
            </AlertDescription>
          </Alert>
        )}

        {renderError && (
          <Alert
            variant="destructive"
            className="animate-enter rounded-lg border-destructive/25 bg-destructive-soft text-foreground"
          >
            <CircleAlert className="size-4 text-destructive" />
            <AlertTitle className="text-xs font-semibold">
              No se pudo recompilar el PDF
            </AlertTitle>
            <AlertDescription className="mt-1 text-xs break-words text-muted-foreground">
              {renderError}
            </AlertDescription>
          </Alert>
        )}

        {manualEdit && manualEdit.warnings.length > 0 && (
          <Alert className="animate-enter rounded-lg border-warning/30 bg-warning-soft text-foreground">
            <AlertTriangle className="size-4 text-warning" />
            <AlertTitle className="text-xs font-semibold">
              Revisá estos cambios: no están respaldados por tu perfil
            </AlertTitle>
            <AlertDescription className="mt-1 text-xs text-foreground/90">
              <ul className="list-disc space-y-0.5 pl-4">
                {manualEdit.warnings.map((warning) => (
                  <li key={warning}>{warning}</li>
                ))}
              </ul>
            </AlertDescription>
          </Alert>
        )}

        {manualEdit && manualEdit.trimmed && (
          <Alert className="animate-enter rounded-lg border-warning/30 bg-warning-soft text-foreground">
            <AlertTriangle className="size-4 text-warning" />
            <AlertTitle className="text-xs font-semibold">
              Ajuste automático para mantener 1 página A4
            </AlertTitle>
            <AlertDescription className="mt-1 text-xs text-foreground/90">
              Tus cambios no entraban en una página A4. Se aplicó:{" "}
              {manualEdit.adjustments.length > 0
                ? manualEdit.adjustments.join("; ")
                : "recorte automático"}
              . El editor se actualizó con el contenido final.
            </AlertDescription>
          </Alert>
        )}

        {result && (
          <div className="rounded-lg border border-border bg-muted/35 px-3 py-2 text-xs">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <span className="font-medium text-foreground">
                Verificación técnica:{" "}
                <span
                  className={cn(
                    "font-mono",
                    result.ats_passed ? "text-success" : "text-warning",
                  )}
                >
                  {result.ats_score}/100 ·{" "}
                  {result.ats_passed ? "ATS aprobado" : "ATS con avisos"}
                </span>
              </span>
              {manualEdit && (
                <span className="font-mono text-[11px] text-muted-foreground tabular-nums">
                  {manualEdit.page_count}{" "}
                  {manualEdit.page_count === 1 ? "página" : "páginas"}
                </span>
              )}
            </div>
            {failedChecks.length > 0 && (
              <ul className="mt-1.5 space-y-0.5 border-t border-border pt-1.5 text-[11px] text-muted-foreground">
                {failedChecks.map((check) => (
                  <li key={check.name}>
                    <span className="font-medium text-destructive">
                      {check.name}:
                    </span>{" "}
                    {check.detail || "no pasó la verificación"}
                  </li>
                ))}
              </ul>
            )}
          </div>
        )}

        {enabledSections.has("summary") && (
          <EditorSection
            title="Resumen / Perfil"
            open={openSections.summary}
            onOpenChange={(open) => setSectionOpen("summary", open)}
          >
            <div>
              <label htmlFor="cv-edit-summary" className={LABEL_CLASS}>
                Resumen profesional
              </label>
              <Textarea
                id="cv-edit-summary"
                value={draft.summary}
                onChange={(event) =>
                  onDraftChange({ ...draft, summary: event.target.value })
                }
                rows={4}
                disabled={isRendering}
                placeholder="Resumen profesional…"
                className={TEXTAREA_CLASS}
              />
              <div className="mt-1.5 flex items-center justify-between font-mono text-[11px] text-muted-foreground tabular-nums">
                <span
                  className={cn(
                    summaryChars > MAX_SUMMARY_CHARS && "text-destructive",
                  )}
                >
                  {summaryChars}/{MAX_SUMMARY_CHARS} caracteres
                </span>
                <span
                  className={cn(
                    summaryLines > MAX_SUMMARY_LINES && "text-destructive",
                  )}
                >
                  {summaryLines}/{MAX_SUMMARY_LINES} líneas
                </span>
              </div>
            </div>
          </EditorSection>
        )}

        {enabledSections.has("experience") && (
          <EditorSection
            title="Experiencia"
            countLabel={`(${draft.experience.length})`}
            open={openSections.experience}
            onOpenChange={(open) => setSectionOpen("experience", open)}
          >
            {draft.experience.length === 0 ? (
              <p className="text-xs text-muted-foreground">
                No hay puestos en esta sección.
              </p>
            ) : (
              draft.experience.map((exp, idx) => {
                const canRemoveRole = draft.experience.length > 1;
                return (
                  <div
                    key={`exp-${idx}`}
                    className="space-y-2.5 rounded-lg border border-border bg-muted/20 p-2.5"
                  >
                    <div className="flex items-center justify-between gap-2">
                      <span className="text-xs font-medium text-foreground">
                        Puesto #{idx + 1}
                      </span>
                      <Button
                        type="button"
                        variant="ghost"
                        size="sm"
                        disabled={isRendering || !canRemoveRole}
                        onClick={() =>
                          onDraftChange({
                            ...draft,
                            experience: removeAt(draft.experience, idx),
                          })
                        }
                        className="h-6 gap-1 rounded-md px-2 text-[11px] text-muted-foreground hover:text-destructive"
                      >
                        <Trash2 className="size-3" />
                        Quitar puesto
                      </Button>
                    </div>

                    <div className="grid grid-cols-1 gap-2 sm:grid-cols-2">
                      <Field
                        id={`cv-edit-exp-${idx}-title`}
                        label="Título"
                        value={exp.title}
                        disabled={isRendering}
                        onChange={(value) =>
                          onDraftChange({
                            ...draft,
                            experience: replaceAt(draft.experience, idx, {
                              ...exp,
                              title: value,
                            }),
                          })
                        }
                      />
                      <Field
                        id={`cv-edit-exp-${idx}-company`}
                        label="Empresa"
                        value={exp.company}
                        disabled={isRendering}
                        onChange={(value) =>
                          onDraftChange({
                            ...draft,
                            experience: replaceAt(draft.experience, idx, {
                              ...exp,
                              company: value,
                            }),
                          })
                        }
                      />
                    </div>

                    <div className="grid grid-cols-1 gap-2 sm:grid-cols-3">
                      <Field
                        id={`cv-edit-exp-${idx}-start`}
                        label="Inicio"
                        value={exp.start}
                        disabled={isRendering}
                        onChange={(value) =>
                          onDraftChange({
                            ...draft,
                            experience: replaceAt(draft.experience, idx, {
                              ...exp,
                              start: value,
                            }),
                          })
                        }
                      />
                      <Field
                        id={`cv-edit-exp-${idx}-end`}
                        label="Fin"
                        value={exp.end ?? ""}
                        placeholder="Actualidad"
                        disabled={isRendering}
                        onChange={(value) =>
                          onDraftChange({
                            ...draft,
                            experience: replaceAt(draft.experience, idx, {
                              ...exp,
                              end: value,
                            }),
                          })
                        }
                      />
                      <Field
                        id={`cv-edit-exp-${idx}-location`}
                        label="Ubicación"
                        value={exp.location ?? ""}
                        disabled={isRendering}
                        onChange={(value) =>
                          onDraftChange({
                            ...draft,
                            experience: replaceAt(draft.experience, idx, {
                              ...exp,
                              location: value,
                            }),
                          })
                        }
                      />
                    </div>

                    <BulletsEditor
                      idPrefix={`cv-edit-exp-${idx}`}
                      bullets={exp.bullets}
                      minBullets={MIN_EXPERIENCE_BULLETS}
                      maxBullets={MAX_EXPERIENCE_BULLETS}
                      disabled={isRendering}
                      onChange={(bullets) =>
                        onDraftChange({
                          ...draft,
                          experience: replaceAt(draft.experience, idx, {
                            ...exp,
                            bullets,
                          }),
                        })
                      }
                    />
                  </div>
                );
              })
            )}
          </EditorSection>
        )}

        {enabledSections.has("projects") && (
          <EditorSection
            title="Proyectos"
            countLabel={`(${draft.projects.length})`}
            open={openSections.projects}
            onOpenChange={(open) => setSectionOpen("projects", open)}
          >
            {draft.projects.length === 0 ? (
              <p className="text-xs text-muted-foreground">
                No hay proyectos incluidos en este CV.
              </p>
            ) : (
              draft.projects.map((proj, idx) => (
                <div
                  key={`proj-${idx}`}
                  className="space-y-2.5 rounded-lg border border-border bg-muted/20 p-2.5"
                >
                  <div className="flex items-center justify-between gap-2">
                    <span className="text-xs font-medium text-foreground">
                      Proyecto #{idx + 1}
                    </span>
                    <Button
                      type="button"
                      variant="ghost"
                      size="sm"
                      disabled={isRendering}
                      onClick={() =>
                        onDraftChange({
                          ...draft,
                          projects: removeAt(draft.projects, idx),
                        })
                      }
                      className="h-6 gap-1 rounded-md px-2 text-[11px] text-muted-foreground hover:text-destructive"
                    >
                      <Trash2 className="size-3" />
                      Quitar proyecto
                    </Button>
                  </div>

                  <div className="grid grid-cols-1 gap-2 sm:grid-cols-2">
                    <Field
                      id={`cv-edit-proj-${idx}-name`}
                      label="Nombre"
                      value={proj.name}
                      disabled={isRendering}
                      onChange={(value) =>
                        onDraftChange({
                          ...draft,
                          projects: replaceAt(draft.projects, idx, {
                            ...proj,
                            name: value,
                          }),
                        })
                      }
                    />
                    <Field
                      id={`cv-edit-proj-${idx}-link`}
                      label="Enlace"
                      value={proj.link ?? ""}
                      disabled={isRendering}
                      onChange={(value) =>
                        onDraftChange({
                          ...draft,
                          projects: replaceAt(draft.projects, idx, {
                            ...proj,
                            link: value,
                          }),
                        })
                      }
                    />
                  </div>

                  <Field
                    id={`cv-edit-proj-${idx}-desc`}
                    label="Descripción"
                    value={proj.description ?? ""}
                    disabled={isRendering}
                    onChange={(value) =>
                      onDraftChange({
                        ...draft,
                        projects: replaceAt(draft.projects, idx, {
                          ...proj,
                          description: value,
                        }),
                      })
                    }
                  />

                  <Field
                    id={`cv-edit-proj-${idx}-tech`}
                    label="Tecnologías (separadas por coma)"
                    value={proj.technologies.join(",")}
                    placeholder="TypeScript, React, Python"
                    disabled={isRendering}
                    onChange={(value) =>
                      onDraftChange({
                        ...draft,
                        projects: replaceAt(draft.projects, idx, {
                          ...proj,
                          technologies: value.split(","),
                        }),
                      })
                    }
                  />

                  <BulletsEditor
                    idPrefix={`cv-edit-proj-${idx}`}
                    bullets={proj.bullets}
                    minBullets={1}
                    maxBullets={MAX_PROJECT_BULLETS}
                    disabled={isRendering}
                    onChange={(bullets) =>
                      onDraftChange({
                        ...draft,
                        projects: replaceAt(draft.projects, idx, {
                          ...proj,
                          bullets,
                        }),
                      })
                    }
                  />
                </div>
              ))
            )}
          </EditorSection>
        )}

        {enabledSections.has("skills") && (
          <EditorSection
            title="Habilidades"
            countLabel={`(${draft.skills.length})`}
            open={openSections.skills}
            onOpenChange={(open) => setSectionOpen("skills", open)}
          >
            {draft.skills.length === 0 ? (
              <p className="text-xs text-muted-foreground">
                No hay grupos de habilidades.
              </p>
            ) : (
              draft.skills.map((group, idx) => {
                const canRemoveGroup = draft.skills.length > 1;
                const nonEmptyCount = group.items
                  .map((item) => item.trim())
                  .filter((item) => item.length > 0).length;
                return (
                  <div
                    key={`skill-${idx}`}
                    className="space-y-2 rounded-lg border border-border bg-muted/20 p-2.5"
                  >
                    <div className="flex items-center justify-between gap-2">
                      <span className="text-xs font-medium text-foreground">
                        Grupo #{idx + 1}{" "}
                        <span className="font-mono text-[11px] font-normal text-muted-foreground">
                          ({nonEmptyCount}/{MAX_SKILL_ITEMS} ítems)
                        </span>
                      </span>
                      <Button
                        type="button"
                        variant="ghost"
                        size="sm"
                        disabled={isRendering || !canRemoveGroup}
                        onClick={() =>
                          onDraftChange({
                            ...draft,
                            skills: removeAt(draft.skills, idx),
                          })
                        }
                        className="h-6 gap-1 rounded-md px-2 text-[11px] text-muted-foreground hover:text-destructive"
                      >
                        <Trash2 className="size-3" />
                        Quitar grupo
                      </Button>
                    </div>

                    <Field
                      id={`cv-edit-skill-${idx}-cat`}
                      label="Categoría"
                      value={group.category}
                      disabled={isRendering}
                      onChange={(value) =>
                        onDraftChange({
                          ...draft,
                          skills: replaceAt(draft.skills, idx, {
                            ...group,
                            category: value,
                          }),
                        })
                      }
                    />
                    <Field
                      id={`cv-edit-skill-${idx}-items`}
                      label="Habilidades (separadas por coma)"
                      value={group.items.join(",")}
                      placeholder="Python, FastAPI, PostgreSQL"
                      disabled={isRendering}
                      onChange={(value) =>
                        onDraftChange({
                          ...draft,
                          skills: replaceAt(draft.skills, idx, {
                            ...group,
                            items: value.split(","),
                          }),
                        })
                      }
                    />
                  </div>
                );
              })
            )}
          </EditorSection>
        )}

        {enabledSections.has("education") && (
          <EditorSection
            title="Educación"
            countLabel={`(${draft.education.length})`}
            open={openSections.education}
            onOpenChange={(open) => setSectionOpen("education", open)}
          >
            {draft.education.length === 0 ? (
              <p className="text-xs text-muted-foreground">
                No hay formación registrada en este CV.
              </p>
            ) : (
              draft.education.map((edu, idx) => (
                <div
                  key={`edu-${idx}`}
                  className="space-y-2 rounded-lg border border-border bg-muted/20 p-2.5"
                >
                  <div className="flex items-center justify-between gap-2">
                    <span className="text-xs font-medium text-foreground">
                      Educación #{idx + 1}
                    </span>
                    <Button
                      type="button"
                      variant="ghost"
                      size="sm"
                      disabled={isRendering}
                      onClick={() =>
                        onDraftChange({
                          ...draft,
                          education: removeAt(draft.education, idx),
                        })
                      }
                      className="h-6 gap-1 rounded-md px-2 text-[11px] text-muted-foreground hover:text-destructive"
                    >
                      <Trash2 className="size-3" />
                      Quitar
                    </Button>
                  </div>
                  <div className="grid grid-cols-1 gap-2 sm:grid-cols-2">
                    <Field
                      id={`cv-edit-edu-${idx}-inst`}
                      label="Institución"
                      value={edu.institution}
                      disabled={isRendering}
                      onChange={(value) =>
                        onDraftChange({
                          ...draft,
                          education: replaceAt(draft.education, idx, {
                            ...edu,
                            institution: value,
                          }),
                        })
                      }
                    />
                    <Field
                      id={`cv-edit-edu-${idx}-degree`}
                      label="Título"
                      value={edu.degree}
                      disabled={isRendering}
                      onChange={(value) =>
                        onDraftChange({
                          ...draft,
                          education: replaceAt(draft.education, idx, {
                            ...edu,
                            degree: value,
                          }),
                        })
                      }
                    />
                  </div>
                  <div className="grid grid-cols-1 gap-2 sm:grid-cols-2">
                    <Field
                      id={`cv-edit-edu-${idx}-dates`}
                      label="Fechas"
                      value={edu.dates ?? ""}
                      disabled={isRendering}
                      onChange={(value) =>
                        onDraftChange({
                          ...draft,
                          education: replaceAt(draft.education, idx, {
                            ...edu,
                            dates: value,
                          }),
                        })
                      }
                    />
                    <Field
                      id={`cv-edit-edu-${idx}-location`}
                      label="Ubicación"
                      value={edu.location ?? ""}
                      disabled={isRendering}
                      onChange={(value) =>
                        onDraftChange({
                          ...draft,
                          education: replaceAt(draft.education, idx, {
                            ...edu,
                            location: value,
                          }),
                        })
                      }
                    />
                  </div>
                  <Field
                    id={`cv-edit-edu-${idx}-details`}
                    label="Detalles"
                    value={edu.details ?? ""}
                    disabled={isRendering}
                    onChange={(value) =>
                      onDraftChange({
                        ...draft,
                        education: replaceAt(draft.education, idx, {
                          ...edu,
                          details: value,
                        }),
                      })
                    }
                  />
                </div>
              ))
            )}
          </EditorSection>
        )}

        {enabledSections.has("certifications") && (
          <EditorSection
            title="Certificaciones / Cursos"
            countLabel={`(${draft.certifications.length})`}
            open={openSections.certifications}
            onOpenChange={(open) => setSectionOpen("certifications", open)}
          >
            {draft.certifications.length === 0 ? (
              <p className="text-xs text-muted-foreground">
                No hay certificaciones incluidas en este CV.
              </p>
            ) : (
              draft.certifications.map((cert, idx) => (
                <div
                  key={`cert-${idx}`}
                  className="space-y-2 rounded-lg border border-border bg-muted/20 p-2.5"
                >
                  <div className="flex items-center justify-between gap-2">
                    <span className="text-xs font-medium text-foreground">
                      Certificación #{idx + 1}
                    </span>
                    <Button
                      type="button"
                      variant="ghost"
                      size="sm"
                      disabled={isRendering}
                      onClick={() =>
                        onDraftChange({
                          ...draft,
                          certifications: removeAt(draft.certifications, idx),
                        })
                      }
                      className="h-6 gap-1 rounded-md px-2 text-[11px] text-muted-foreground hover:text-destructive"
                    >
                      <Trash2 className="size-3" />
                      Quitar
                    </Button>
                  </div>
                  <div className="grid grid-cols-1 gap-2 sm:grid-cols-2">
                    <Field
                      id={`cv-edit-cert-${idx}-name`}
                      label="Nombre"
                      value={cert.name}
                      disabled={isRendering}
                      onChange={(value) =>
                        onDraftChange({
                          ...draft,
                          certifications: replaceAt(draft.certifications, idx, {
                            ...cert,
                            name: value,
                          }),
                        })
                      }
                    />
                    <Field
                      id={`cv-edit-cert-${idx}-issuer`}
                      label="Emisor"
                      value={cert.issuer ?? ""}
                      disabled={isRendering}
                      onChange={(value) =>
                        onDraftChange({
                          ...draft,
                          certifications: replaceAt(draft.certifications, idx, {
                            ...cert,
                            issuer: value,
                          }),
                        })
                      }
                    />
                  </div>
                  <div className="grid grid-cols-1 gap-2 sm:grid-cols-2">
                    <Field
                      id={`cv-edit-cert-${idx}-date`}
                      label="Fecha"
                      value={cert.date ?? ""}
                      disabled={isRendering}
                      onChange={(value) =>
                        onDraftChange({
                          ...draft,
                          certifications: replaceAt(draft.certifications, idx, {
                            ...cert,
                            date: value,
                          }),
                        })
                      }
                    />
                    <Field
                      id={`cv-edit-cert-${idx}-link`}
                      label="Enlace"
                      value={cert.link ?? ""}
                      disabled={isRendering}
                      onChange={(value) =>
                        onDraftChange({
                          ...draft,
                          certifications: replaceAt(draft.certifications, idx, {
                            ...cert,
                            link: value,
                          }),
                        })
                      }
                    />
                  </div>
                </div>
              ))
            )}
          </EditorSection>
        )}

        {enabledSections.has("languages") && (
          <EditorSection
            title="Idiomas"
            countLabel={`(${draft.languages.length})`}
            open={openSections.languages}
            onOpenChange={(open) => setSectionOpen("languages", open)}
          >
            {draft.languages.length === 0 ? (
              <p className="text-xs text-muted-foreground">
                No hay idiomas incluidos en este CV.
              </p>
            ) : (
              draft.languages.map((language, idx) => (
                <div
                  key={`lang-${idx}`}
                  className="space-y-2 rounded-lg border border-border bg-muted/20 p-2.5"
                >
                  <div className="flex items-center justify-between gap-2">
                    <span className="text-xs font-medium text-foreground">
                      Idioma #{idx + 1}
                    </span>
                    <Button
                      type="button"
                      variant="ghost"
                      size="sm"
                      disabled={isRendering}
                      onClick={() =>
                        onDraftChange({
                          ...draft,
                          languages: removeAt(draft.languages, idx),
                        })
                      }
                      className="h-6 gap-1 rounded-md px-2 text-[11px] text-muted-foreground hover:text-destructive"
                    >
                      <Trash2 className="size-3" />
                      Quitar
                    </Button>
                  </div>
                  <div className="grid grid-cols-1 gap-2 sm:grid-cols-2">
                    <Field
                      id={`cv-edit-lang-${idx}-name`}
                      label="Idioma"
                      value={language.name}
                      disabled={isRendering}
                      onChange={(value) =>
                        onDraftChange({
                          ...draft,
                          languages: replaceAt(draft.languages, idx, {
                            ...language,
                            name: value,
                          }),
                        })
                      }
                    />
                    <Field
                      id={`cv-edit-lang-${idx}-level`}
                      label="Nivel"
                      value={language.level}
                      disabled={isRendering}
                      onChange={(value) =>
                        onDraftChange({
                          ...draft,
                          languages: replaceAt(draft.languages, idx, {
                            ...language,
                            level: value,
                          }),
                        })
                      }
                    />
                  </div>
                </div>
              ))
            )}
          </EditorSection>
        )}

        {enabledSections.has("references") && (
          <EditorSection
            title="Referencias"
            countLabel={`(${draft.references.length})`}
            open={openSections.references}
            onOpenChange={(open) => setSectionOpen("references", open)}
          >
            {draft.references.length === 0 ? (
              <p className="text-xs text-muted-foreground">
                No hay referencias incluidas en este CV.
              </p>
            ) : (
              draft.references.map((ref, idx) => (
                <div
                  key={`ref-${idx}`}
                  className="space-y-2 rounded-lg border border-border bg-muted/20 p-2.5"
                >
                  <div className="flex items-center justify-between gap-2">
                    <span className="text-xs font-medium text-foreground">
                      Referencia #{idx + 1}
                    </span>
                    <Button
                      type="button"
                      variant="ghost"
                      size="sm"
                      disabled={isRendering}
                      onClick={() =>
                        onDraftChange({
                          ...draft,
                          references: removeAt(draft.references, idx),
                        })
                      }
                      className="h-6 gap-1 rounded-md px-2 text-[11px] text-muted-foreground hover:text-destructive"
                    >
                      <Trash2 className="size-3" />
                      Quitar
                    </Button>
                  </div>
                  <div className="grid grid-cols-1 gap-2 sm:grid-cols-2">
                    <Field
                      id={`cv-edit-ref-${idx}-name`}
                      label="Nombre"
                      value={ref.name}
                      disabled={isRendering}
                      onChange={(value) =>
                        onDraftChange({
                          ...draft,
                          references: replaceAt(draft.references, idx, {
                            ...ref,
                            name: value,
                          }),
                        })
                      }
                    />
                    <Field
                      id={`cv-edit-ref-${idx}-role`}
                      label="Rol"
                      value={ref.role ?? ""}
                      disabled={isRendering}
                      onChange={(value) =>
                        onDraftChange({
                          ...draft,
                          references: replaceAt(draft.references, idx, {
                            ...ref,
                            role: value,
                          }),
                        })
                      }
                    />
                  </div>
                  <div className="grid grid-cols-1 gap-2 sm:grid-cols-2">
                    <Field
                      id={`cv-edit-ref-${idx}-company`}
                      label="Empresa"
                      value={ref.company ?? ""}
                      disabled={isRendering}
                      onChange={(value) =>
                        onDraftChange({
                          ...draft,
                          references: replaceAt(draft.references, idx, {
                            ...ref,
                            company: value,
                          }),
                        })
                      }
                    />
                    <Field
                      id={`cv-edit-ref-${idx}-contact`}
                      label="Contacto"
                      value={ref.contact ?? ""}
                      disabled={isRendering}
                      onChange={(value) =>
                        onDraftChange({
                          ...draft,
                          references: replaceAt(draft.references, idx, {
                            ...ref,
                            contact: value,
                          }),
                        })
                      }
                    />
                  </div>
                </div>
              ))
            )}
          </EditorSection>
        )}
      </div>
    </section>
  );
}
