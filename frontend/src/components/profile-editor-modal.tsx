import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import {
  AlertTriangle,
  CheckCircle2,
  ChevronDown,
  ChevronUp,
  FileUp,
  Loader2,
  Plus,
  ShieldCheck,
  Sparkles,
  Trash2,
  Upload,
} from "lucide-react";
import { toast } from "sonner";

import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { Textarea } from "@/components/ui/textarea";
import { getCvAgentApi } from "@/lib/browser-api";
import type {
  CvSchemaId,
  ProfileAchievement,
  ProfileCertification,
  ProfileData,
  ProfileEducation,
  ProfileExperience,
  ProfileLanguage,
  ProfileProject,
  ProfileReference,
  ProfileResponsibility,
  ProfileSkillEntry,
  ProfileSummary,
  ProfileValidationError,
  SkillProficiency,
} from "@/types/cv-agent";

export type ProfileEditorMode = "create" | "edit" | "import";

interface ProfileEditorModalProps {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  mode: ProfileEditorMode;
  profileId?: string | null;
  provider?: string | null;
  model?: string | null;
  onSaved: (entry: ProfileSummary) => void | Promise<void>;
}

const INPUT_CLASS =
  "h-9 w-full rounded-lg border border-input bg-background px-2.5 text-xs text-foreground transition-colors outline-none placeholder:text-muted-foreground/70 focus-visible:border-ring focus-visible:ring-2 focus-visible:ring-ring/15 disabled:opacity-50";

const LABEL_CLASS = "mb-1 block text-[11px] font-medium text-muted-foreground";

function createEmptyProfile(): ProfileData {
  return {
    schema_version: 2,
    default_schema: "it",
    personal: {
      name: "",
      email: "",
      phone: "",
      location: "",
      linkedin: "",
      github: "",
      portfolio: "",
      availability: "",
    },
    summary_base: "",
    experience: [],
    projects: [],
    skills: {
      languages: [],
      frameworks: [],
      cloud: [],
      databases: [],
      tools: [],
    },
    skill_entries: [],
    education: [],
    certifications: [],
    languages: [],
    references: [],
  };
}

function normalizeLoadedProfile(raw: ProfileData): ProfileData {
  return {
    schema_version: raw.schema_version ?? 2,
    default_schema: raw.default_schema ?? "it",
    personal: {
      name: raw.personal?.name ?? "",
      email: raw.personal?.email ?? "",
      phone: raw.personal?.phone ?? "",
      location: raw.personal?.location ?? "",
      linkedin: raw.personal?.linkedin ?? "",
      github: raw.personal?.github ?? "",
      portfolio: raw.personal?.portfolio ?? "",
      availability: raw.personal?.availability ?? "",
      availability_en: raw.personal?.availability_en ?? null,
    },
    summary_base: raw.summary_base ?? "",
    experience: (raw.experience ?? []).map((exp) => ({
      ...exp,
      company: exp.company ?? "",
      title: exp.title ?? "",
      start: exp.start ?? "",
      end: exp.end ?? "",
      location: exp.location ?? "",
      responsibilities: (exp.responsibilities ?? []).map((resp) => ({
        ...resp,
        text: resp.text ?? "",
        tags: resp.tags ?? [],
      })),
      achievements: (exp.achievements ?? []).map((ach) => ({
        ...ach,
        text: ach.text ?? "",
        tags: ach.tags ?? [],
        metrics: ach.metrics ?? [],
      })),
    })),
    projects: (raw.projects ?? []).map((proj) => ({
      ...proj,
      name: proj.name ?? "",
      description: proj.description ?? "",
      technologies: proj.technologies ?? [],
      highlights: proj.highlights ?? [],
      link: proj.link ?? "",
    })),
    skills: raw.skills ?? {},
    skill_entries: (raw.skill_entries ?? []).map((entry) => ({
      ...entry,
      name: entry.name ?? "",
      category: entry.category || "general",
      proficiency: entry.proficiency ?? "unspecified",
      synonyms: entry.synonyms ?? [],
      evidence_ids: entry.evidence_ids ?? [],
    })),
    education: (raw.education ?? []).map((edu) => ({
      ...edu,
      institution: edu.institution ?? "",
      degree: edu.degree ?? "",
      dates: edu.dates ?? "",
      location: edu.location ?? "",
      details: edu.details ?? "",
    })),
    certifications: (raw.certifications ?? []).map((cert) => ({
      ...cert,
      name: cert.name ?? "",
      issuer: cert.issuer ?? "",
      date: cert.date ?? "",
      link: cert.link ?? "",
    })),
    languages: (raw.languages ?? []).map((lang) => ({
      ...lang,
      name: lang.name ?? "",
      level: lang.level ?? "",
    })),
    references: (raw.references ?? []).map((ref) => ({
      ...ref,
      name: ref.name ?? "",
      role: ref.role ?? "",
      company: ref.company ?? "",
      contact: ref.contact ?? "",
    })),
  };
}

function splitCommaList(value: string): string[] {
  return value
    .split(",")
    .map((item) => item.trim())
    .filter(Boolean);
}

function joinCommaList(items?: string[] | null): string {
  return (items ?? []).join(", ");
}

function CommaListInput({
  value,
  onChange,
  className,
  placeholder,
}: {
  value?: string[] | null;
  onChange: (items: string[]) => void;
  className?: string;
  placeholder?: string;
}) {
  const formatted = joinCommaList(value);
  const [draft, setDraft] = useState(formatted);
  const [focused, setFocused] = useState(false);

  return (
    <input
      type="text"
      value={focused ? draft : formatted}
      onFocus={() => {
        setDraft(formatted);
        setFocused(true);
      }}
      onBlur={() => {
        setFocused(false);
        const parsed = splitCommaList(draft);
        setDraft(joinCommaList(parsed));
        onChange(parsed);
      }}
      onChange={(e) => {
        const raw = e.target.value;
        setDraft(raw);
        onChange(splitCommaList(raw));
      }}
      className={className}
      placeholder={placeholder}
    />
  );
}

function LinesListTextarea({
  value,
  onChange,
  rows,
  className,
  placeholder,
}: {
  value?: string[] | null;
  onChange: (items: string[]) => void;
  rows?: number;
  className?: string;
  placeholder?: string;
}) {
  const formatted = (value ?? []).join("\n");
  const [draft, setDraft] = useState(formatted);
  const [focused, setFocused] = useState(false);

  return (
    <Textarea
      value={focused ? draft : formatted}
      onFocus={() => {
        setDraft(formatted);
        setFocused(true);
      }}
      onBlur={() => {
        setFocused(false);
        const parsed = readTextListFromLines(draft);
        setDraft(parsed.join("\n"));
        onChange(parsed);
      }}
      onChange={(e) => {
        const raw = e.target.value;
        setDraft(raw);
        onChange(readTextListFromLines(raw));
      }}
      rows={rows}
      className={className}
      placeholder={placeholder}
    />
  );
}

function validateProfileClient(profile: ProfileData): ProfileValidationError[] {
  const errors: ProfileValidationError[] = [];
  const emailRegex = /^[^\s@]+@[^\s@]+\.[^\s@]+$/;

  if (!profile.personal.name.trim()) {
    errors.push({
      field: "personal.name",
      message: "El nombre completo es obligatorio.",
    });
  }
  if (!profile.personal.email.trim()) {
    errors.push({
      field: "personal.email",
      message: "El email es obligatorio.",
    });
  } else if (!emailRegex.test(profile.personal.email.trim())) {
    errors.push({
      field: "personal.email",
      message: "Ingresá un email válido.",
    });
  }
  if (!profile.summary_base.trim()) {
    errors.push({
      field: "summary_base",
      message: "El resumen base es obligatorio.",
    });
  }

  profile.experience.forEach((exp, idx) => {
    if (!exp.company.trim()) {
      errors.push({
        field: `experience.${idx}.company`,
        message: `Experiencia #${idx + 1}: falta la empresa.`,
      });
    }
    if (!exp.title.trim()) {
      errors.push({
        field: `experience.${idx}.title`,
        message: `Experiencia #${idx + 1}: falta el puesto.`,
      });
    }
    if (!exp.start.trim()) {
      errors.push({
        field: `experience.${idx}.start`,
        message: `Experiencia #${idx + 1}: falta la fecha de inicio.`,
      });
    }
    exp.responsibilities.forEach((resp, rIdx) => {
      if (!resp.text.trim()) {
        errors.push({
          field: `experience.${idx}.responsibilities.${rIdx}.text`,
          message: `Experiencia #${idx + 1}, responsabilidad #${rIdx + 1}: el texto no puede estar vacío.`,
        });
      }
    });
    exp.achievements.forEach((ach, aIdx) => {
      if (!ach.text.trim()) {
        errors.push({
          field: `experience.${idx}.achievements.${aIdx}.text`,
          message: `Experiencia #${idx + 1}, logro #${aIdx + 1}: el texto no puede estar vacío.`,
        });
      }
    });
  });

  profile.projects.forEach((proj, idx) => {
    if (!proj.name.trim()) {
      errors.push({
        field: `projects.${idx}.name`,
        message: `Proyecto #${idx + 1}: falta el nombre.`,
      });
    }
    if (!proj.description.trim()) {
      errors.push({
        field: `projects.${idx}.description`,
        message: `Proyecto #${idx + 1}: falta la descripción.`,
      });
    }
  });

  profile.skill_entries.forEach((entry, idx) => {
    if (!entry.name.trim()) {
      errors.push({
        field: `skill_entries.${idx}.name`,
        message: `Habilidad #${idx + 1}: falta el nombre.`,
      });
    }
  });

  profile.education.forEach((edu, idx) => {
    if (!edu.institution.trim()) {
      errors.push({
        field: `education.${idx}.institution`,
        message: `Educación #${idx + 1}: falta la institución.`,
      });
    }
    if (!edu.degree.trim()) {
      errors.push({
        field: `education.${idx}.degree`,
        message: `Educación #${idx + 1}: falta el título o carrera.`,
      });
    }
  });

  profile.certifications.forEach((cert, idx) => {
    if (!cert.name.trim()) {
      errors.push({
        field: `certifications.${idx}.name`,
        message: `Certificación #${idx + 1}: falta el nombre.`,
      });
    }
  });

  profile.languages.forEach((lang, idx) => {
    if (!lang.name.trim()) {
      errors.push({
        field: `languages.${idx}.name`,
        message: `Idioma #${idx + 1}: falta el idioma.`,
      });
    }
    if (!lang.level.trim()) {
      errors.push({
        field: `languages.${idx}.level`,
        message: `Idioma #${idx + 1}: falta el nivel.`,
      });
    }
  });

  profile.references.forEach((ref, idx) => {
    if (!ref.name.trim()) {
      errors.push({
        field: `references.${idx}.name`,
        message: `Referencia #${idx + 1}: falta el nombre.`,
      });
    }
  });

  return errors;
}

function cleanProfileForSave(profile: ProfileData): ProfileData {
  const opt = (val?: string | null) => {
    const trimmed = (val ?? "").trim();
    return trimmed || null;
  };

  return {
    ...profile,
    schema_version: 2,
    personal: {
      ...profile.personal,
      name: profile.personal.name.trim(),
      email: profile.personal.email.trim(),
      phone: opt(profile.personal.phone),
      location: opt(profile.personal.location),
      linkedin: opt(profile.personal.linkedin),
      github: opt(profile.personal.github),
      portfolio: opt(profile.personal.portfolio),
      availability: opt(profile.personal.availability),
    },
    summary_base: profile.summary_base.trim(),
    experience: profile.experience.map((exp) => ({
      ...exp,
      company: exp.company.trim(),
      title: exp.title.trim(),
      start: exp.start.trim(),
      end: opt(exp.end),
      location: opt(exp.location),
      responsibilities: exp.responsibilities.map((r) => ({
        ...r,
        text: r.text.trim(),
        tags: r.tags.map((t) => t.trim()).filter(Boolean),
      })),
      achievements: exp.achievements.map((a) => ({
        ...a,
        text: a.text.trim(),
        tags: a.tags.map((t) => t.trim()).filter(Boolean),
        metrics:
          a.metrics && a.metrics.length > 0
            ? a.metrics.map((m) => m.trim()).filter(Boolean)
            : null,
      })),
    })),
    projects: profile.projects.map((proj) => ({
      ...proj,
      name: proj.name.trim(),
      description: proj.description.trim(),
      technologies: proj.technologies.map((t) => t.trim()).filter(Boolean),
      highlights: proj.highlights.map((h) => h.trim()).filter(Boolean),
      link: opt(proj.link),
    })),
    skill_entries: profile.skill_entries.map((entry) => ({
      ...entry,
      name: entry.name.trim(),
      category: entry.category.trim() || "general",
      synonyms: entry.synonyms.map((s) => s.trim()).filter(Boolean),
    })),
    education: profile.education.map((edu) => ({
      ...edu,
      institution: edu.institution.trim(),
      degree: edu.degree.trim(),
      dates: opt(edu.dates),
      location: opt(edu.location),
      details: opt(edu.details),
    })),
    certifications: profile.certifications.map((cert) => ({
      ...cert,
      name: cert.name.trim(),
      issuer: opt(cert.issuer),
      date: opt(cert.date),
      link: opt(cert.link),
    })),
    languages: profile.languages.map((lang) => ({
      ...lang,
      name: lang.name.trim(),
      level: lang.level.trim(),
    })),
    references: profile.references.map((ref) => ({
      ...ref,
      name: ref.name.trim(),
      role: opt(ref.role),
      company: opt(ref.company),
      contact: opt(ref.contact),
    })),
  };
}

function readFileAsBase64(file: File): Promise<string> {
  return new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.onload = () => {
      const result = typeof reader.result === "string" ? reader.result : "";
      const base64 = result.includes(",") ? result.split(",")[1] : result;
      if (!base64) {
        reject(new Error("No se pudo leer el contenido del PDF."));
        return;
      }
      resolve(base64);
    };
    reader.onerror = () =>
      reject(new Error("Error al leer el archivo PDF seleccionado."));
    reader.readAsDataURL(file);
  });
}

function readTextListFromLines(value: string): string[] {
  return value
    .split("\n")
    .map((line) => line.trim())
    .filter(Boolean);
}

export function ProfileEditorModal({
  open,
  onOpenChange,
  mode,
  profileId,
  provider,
  model,
  onSaved,
}: ProfileEditorModalProps) {
  const [activeTab, setActiveTab] = useState("personal");
  const [profile, setProfile] = useState<ProfileData>(createEmptyProfile);
  const [filename, setFilename] = useState("");
  const [loading, setLoading] = useState(false);
  const [saving, setSaving] = useState(false);
  const [validating, setValidating] = useState(false);
  const [loadError, setLoadError] = useState<string | null>(null);
  const [serverErrors, setServerErrors] = useState<ProfileValidationError[]>([]);
  const [serverValidatedOk, setServerValidatedOk] = useState(false);
  const [showValidation, setShowValidation] = useState(false);
  const [showSkillsPreview, setShowSkillsPreview] = useState(false);

  // Import draft state
  const [showImporter, setShowImporter] = useState(false);
  const [importText, setImportText] = useState("");
  const [importPdfFile, setImportPdfFile] = useState<File | null>(null);
  const [importingDraft, setImportingDraft] = useState(false);
  const [draftBanner, setDraftBanner] = useState<{
    warnings: string[];
    extractedChars: number;
  } | null>(null);
  const pdfInputRef = useRef<HTMLInputElement | null>(null);

  const isEditing = mode === "edit" && Boolean(profileId);

  useEffect(() => {
    if (!open) return;

    setActiveTab("personal");
    setLoadError(null);
    setServerErrors([]);
    setServerValidatedOk(false);
    setShowValidation(false);
    setShowSkillsPreview(false);
    setDraftBanner(null);
    setImportText("");
    setImportPdfFile(null);
    setFilename("");
    setShowImporter(mode === "import");

    if (mode === "edit" && profileId) {
      setLoading(true);
      void getCvAgentApi()
        .getProfile(profileId)
        .then((res) => {
          if (!res.ok || !res.profile) {
            setLoadError(res.error ?? "No se pudo cargar el perfil.");
            return;
          }
          setProfile(normalizeLoadedProfile(res.profile));
        })
        .catch((err) => {
          setLoadError(
            err instanceof Error ? err.message : "Error al cargar el perfil.",
          );
        })
        .finally(() => setLoading(false));
    } else {
      setProfile(createEmptyProfile());
      setLoading(false);
    }
  }, [open, mode, profileId]);

  const clientErrors = useMemo(() => validateProfileClient(profile), [profile]);
  const visibleClientErrors = useMemo(
    () => (showValidation ? clientErrors : []),
    [showValidation, clientErrors],
  );
  const errorByField = useMemo(() => {
    const map = new Map<string, string>();
    for (const err of [...visibleClientErrors, ...serverErrors]) {
      if (err.field && !map.has(err.field)) {
        map.set(err.field, err.message);
      }
    }
    return map;
  }, [visibleClientErrors, serverErrors]);

  const fieldError = (field: string) => errorByField.get(field);

  const handleImportDraft = useCallback(async () => {
    if (!importText.trim() && !importPdfFile) {
      toast.error("Subí un PDF o pegá el texto de un CV para importar.");
      return;
    }

    setImportingDraft(true);
    try {
      let pdfBase64: string | undefined;
      if (importPdfFile) {
        pdfBase64 = await readFileAsBase64(importPdfFile);
      }
      const res = await getCvAgentApi().importProfileDraft({
        text: importText.trim() || undefined,
        pdfBase64,
        provider: provider ?? undefined,
        model: model ?? undefined,
      });

      if (!res.ok || !res.profile) {
        toast.error(res.error ?? "No se pudo generar el borrador del perfil.");
        return;
      }

      setProfile(normalizeLoadedProfile(res.profile));
      setServerErrors([]);
      setServerValidatedOk(false);
      setShowImporter(false);
      setActiveTab("personal");
      setDraftBanner({
        warnings: res.warnings ?? [],
        extractedChars: res.extracted_chars ?? 0,
      });
      toast.success("Borrador importado. Revisá los datos antes de guardar.");
    } catch (err) {
      toast.error(
        err instanceof Error ? err.message : "Error al importar el borrador.",
      );
    } finally {
      setImportingDraft(false);
    }
  }, [importPdfFile, importText, model, provider]);

  const handleValidateServer = useCallback(async () => {
    setShowValidation(true);
    setValidating(true);
    setServerValidatedOk(false);
    try {
      const cleaned = cleanProfileForSave(profile);
      const res = await getCvAgentApi().validateProfile(cleaned);
      setServerErrors(res.errors ?? []);
      if (res.ok) {
        setServerValidatedOk(true);
        toast.success("Perfil válido según el esquema del servidor.");
      } else {
        toast.error(
          `Se encontraron ${res.errors.length} error(es) de validación.`,
        );
      }
    } catch (err) {
      toast.error(
        err instanceof Error ? err.message : "No se pudo validar el perfil.",
      );
    } finally {
      setValidating(false);
    }
  }, [profile]);

  const handleSave = useCallback(async () => {
    setShowValidation(true);
    if (clientErrors.length > 0) {
      toast.error(clientErrors[0].message);
      return;
    }

    setSaving(true);
    try {
      const cleaned = cleanProfileForSave(profile);
      const validation = await getCvAgentApi().validateProfile(cleaned);
      if (!validation.ok) {
        setServerErrors(validation.errors ?? []);
        toast.error(
          validation.errors?.[0]?.message ??
            "Corregí los errores de validación antes de guardar.",
        );
        return;
      }

      const res = await getCvAgentApi().saveProfile({
        profile: validation.profile ?? cleaned,
        id: isEditing ? (profileId ?? undefined) : undefined,
        filename: !isEditing && filename.trim() ? filename.trim() : undefined,
      });

      if (!res.ok || !res.entry) {
        toast.error(res.error ?? "No se pudo guardar el perfil.");
        return;
      }

      toast.success(`Perfil guardado: ${res.entry.name}`);
      await onSaved(res.entry);
      onOpenChange(false);
    } catch (err) {
      toast.error(
        err instanceof Error ? err.message : "Error al guardar el perfil.",
      );
    } finally {
      setSaving(false);
    }
  }, [
    clientErrors,
    filename,
    isEditing,
    onOpenChange,
    onSaved,
    profile,
    profileId,
  ]);

  // Updaters
  const updatePersonal = (
    key: keyof ProfileData["personal"],
    value: string,
  ) => {
    setServerValidatedOk(false);
    setProfile((prev) => ({
      ...prev,
      personal: { ...prev.personal, [key]: value },
    }));
  };

  const addExperience = () => {
    const next: ProfileExperience = {
      company: "",
      title: "",
      start: "",
      end: "",
      location: "",
      responsibilities: [{ text: "", tags: [] }],
      achievements: [],
    };
    setProfile((prev) => ({
      ...prev,
      experience: [...prev.experience, next],
    }));
  };

  const updateExperience = (
    index: number,
    patch: Partial<ProfileExperience>,
  ) => {
    setProfile((prev) => ({
      ...prev,
      experience: prev.experience.map((item, i) =>
        i === index ? { ...item, ...patch } : item,
      ),
    }));
  };

  const removeExperience = (index: number) => {
    setProfile((prev) => ({
      ...prev,
      experience: prev.experience.filter((_, i) => i !== index),
    }));
  };

  const addProject = () => {
    const next: ProfileProject = {
      name: "",
      description: "",
      technologies: [],
      highlights: [],
      link: "",
    };
    setProfile((prev) => ({
      ...prev,
      projects: [...prev.projects, next],
    }));
  };

  const updateProject = (index: number, patch: Partial<ProfileProject>) => {
    setProfile((prev) => ({
      ...prev,
      projects: prev.projects.map((item, i) =>
        i === index ? { ...item, ...patch } : item,
      ),
    }));
  };

  const removeProject = (index: number) => {
    setProfile((prev) => ({
      ...prev,
      projects: prev.projects.filter((_, i) => i !== index),
    }));
  };

  const addSkillEntry = () => {
    const next: ProfileSkillEntry = {
      name: "",
      category: "general",
      proficiency: "unspecified",
      synonyms: [],
      evidence_ids: [],
    };
    setProfile((prev) => ({
      ...prev,
      skill_entries: [next, ...prev.skill_entries],
    }));
  };

  const updateSkillEntry = (
    index: number,
    patch: Partial<ProfileSkillEntry>,
  ) => {
    setProfile((prev) => ({
      ...prev,
      skill_entries: prev.skill_entries.map((item, i) =>
        i === index ? { ...item, ...patch } : item,
      ),
    }));
  };

  const removeSkillEntry = (index: number) => {
    setProfile((prev) => ({
      ...prev,
      skill_entries: prev.skill_entries.filter((_, i) => i !== index),
    }));
  };

  const addEducation = () => {
    const next: ProfileEducation = {
      institution: "",
      degree: "",
      dates: "",
      location: "",
      details: "",
    };
    setProfile((prev) => ({
      ...prev,
      education: [...prev.education, next],
    }));
  };

  const updateEducation = (
    index: number,
    patch: Partial<ProfileEducation>,
  ) => {
    setProfile((prev) => ({
      ...prev,
      education: prev.education.map((item, i) =>
        i === index ? { ...item, ...patch } : item,
      ),
    }));
  };

  const removeEducation = (index: number) => {
    setProfile((prev) => ({
      ...prev,
      education: prev.education.filter((_, i) => i !== index),
    }));
  };

  const addCertification = () => {
    const next: ProfileCertification = {
      name: "",
      issuer: "",
      date: "",
      link: "",
    };
    setProfile((prev) => ({
      ...prev,
      certifications: [...prev.certifications, next],
    }));
  };

  const updateCertification = (
    index: number,
    patch: Partial<ProfileCertification>,
  ) => {
    setProfile((prev) => ({
      ...prev,
      certifications: prev.certifications.map((item, i) =>
        i === index ? { ...item, ...patch } : item,
      ),
    }));
  };

  const removeCertification = (index: number) => {
    setProfile((prev) => ({
      ...prev,
      certifications: prev.certifications.filter((_, i) => i !== index),
    }));
  };

  const addLanguage = () => {
    const next: ProfileLanguage = { name: "", level: "" };
    setProfile((prev) => ({
      ...prev,
      languages: [...prev.languages, next],
    }));
  };

  const updateLanguage = (index: number, patch: Partial<ProfileLanguage>) => {
    setProfile((prev) => ({
      ...prev,
      languages: prev.languages.map((item, i) =>
        i === index ? { ...item, ...patch } : item,
      ),
    }));
  };

  const removeLanguage = (index: number) => {
    setProfile((prev) => ({
      ...prev,
      languages: prev.languages.filter((_, i) => i !== index),
    }));
  };

  const addReference = () => {
    const next: ProfileReference = {
      name: "",
      role: "",
      company: "",
      contact: "",
    };
    setProfile((prev) => ({
      ...prev,
      references: [...prev.references, next],
    }));
  };

  const updateReference = (
    index: number,
    patch: Partial<ProfileReference>,
  ) => {
    setProfile((prev) => ({
      ...prev,
      references: prev.references.map((item, i) =>
        i === index ? { ...item, ...patch } : item,
      ),
    }));
  };

  const removeReference = (index: number) => {
    setProfile((prev) => ({
      ...prev,
      references: prev.references.filter((_, i) => i !== index),
    }));
  };

  const allErrors = [...visibleClientErrors, ...serverErrors];

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent className="flex max-h-[90vh] flex-col gap-3 p-5 sm:max-w-4xl">
        <DialogHeader className="shrink-0">
          <div className="flex flex-wrap items-center justify-between gap-2 pr-7">
            <div>
              <DialogTitle className="text-base font-semibold">
                {isEditing ? "Editar perfil" : "Nuevo perfil"}
              </DialogTitle>
              <DialogDescription className="text-xs">
                Editá tus datos estructurados o importá un CV existente para
                completar el borrador automáticamente.
              </DialogDescription>
            </div>
            <Button
              type="button"
              variant={showImporter ? "secondary" : "outline"}
              size="sm"
              onClick={() => setShowImporter((prev) => !prev)}
              className="btn-press h-8 gap-1.5 rounded-lg text-xs"
              disabled={loading || saving}
            >
              <Sparkles className="size-3.5 text-primary" />
              Importar desde PDF/Texto
            </Button>
          </div>
        </DialogHeader>

        {loading ? (
          <div className="flex flex-1 items-center justify-center gap-2 py-16 text-xs text-muted-foreground">
            <Loader2 className="size-4 animate-spin" />
            Cargando perfil…
          </div>
        ) : loadError ? (
          <Alert variant="destructive">
            <AlertTitle>No se pudo cargar el perfil</AlertTitle>
            <AlertDescription>{loadError}</AlertDescription>
          </Alert>
        ) : (
          <div className="scroll-slim min-h-0 flex-1 space-y-3 overflow-y-auto pr-1">
            {draftBanner && (
              <Alert className="border-amber-500/40 bg-amber-500/10">
                <AlertTriangle className="size-4 text-amber-600" />
                <AlertTitle className="text-xs font-semibold">
                  Borrador importado: revisá y confirmá los datos antes de
                  guardar
                </AlertTitle>
                <AlertDescription className="space-y-1 text-xs">
                  <p>
                    Se procesaron {draftBanner.extractedChars.toLocaleString()}{" "}
                    caracteres. Verificá fechas, métricas y habilidades antes de
                    guardar.
                  </p>
                  {draftBanner.warnings.length > 0 && (
                    <ul className="list-disc space-y-0.5 pl-4 text-[11px]">
                      {draftBanner.warnings.map((warning, i) => (
                        <li key={i}>{warning}</li>
                      ))}
                    </ul>
                  )}
                </AlertDescription>
              </Alert>
            )}

            {showImporter && (
              <Card className="border-primary/25 bg-muted/20">
                <CardHeader className="pb-2">
                  <CardTitle className="flex items-center gap-2 text-sm">
                    <FileUp className="size-4 text-primary" />
                    Importador asistido desde PDF o texto
                  </CardTitle>
                </CardHeader>
                <CardContent className="space-y-3">
                  <div className="flex flex-wrap items-center gap-2">
                    <input
                      ref={pdfInputRef}
                      type="file"
                      accept=".pdf,application/pdf"
                      className="hidden"
                      onChange={(e) => {
                        const file = e.target.files?.[0] ?? null;
                        setImportPdfFile(file);
                      }}
                    />
                    <Button
                      type="button"
                      variant="outline"
                      size="sm"
                      className="h-8 gap-1.5 text-xs"
                      onClick={() => pdfInputRef.current?.click()}
                      disabled={importingDraft}
                    >
                      <Upload className="size-3.5" />
                      {importPdfFile ? "Cambiar PDF" : "Subir archivo .pdf"}
                    </Button>
                    {importPdfFile && (
                      <Badge variant="secondary" className="gap-1.5 text-xs">
                        {importPdfFile.name}
                        <button
                          type="button"
                          onClick={() => setImportPdfFile(null)}
                          className="ml-1 text-muted-foreground hover:text-foreground"
                          aria-label="Quitar PDF"
                        >
                          ×
                        </button>
                      </Badge>
                    )}
                  </div>

                  <div>
                    <label htmlFor="import-cv-text" className={LABEL_CLASS}>
                      O pegá el texto completo de tu CV existente
                    </label>
                    <Textarea
                      id="import-cv-text"
                      value={importText}
                      onChange={(e) => setImportText(e.target.value)}
                      placeholder="Pegá acá el contenido de tu CV en texto plano..."
                      rows={5}
                      className="resize-none text-xs"
                      disabled={importingDraft}
                    />
                  </div>

                  <div className="flex items-center justify-end gap-2">
                    <Button
                      type="button"
                      variant="ghost"
                      size="sm"
                      onClick={() => setShowImporter(false)}
                      disabled={importingDraft}
                    >
                      Cerrar importador
                    </Button>
                    <Button
                      type="button"
                      size="sm"
                      onClick={() => void handleImportDraft()}
                      disabled={
                        importingDraft || (!importText.trim() && !importPdfFile)
                      }
                      className="gap-1.5"
                    >
                      {importingDraft ? (
                        <Loader2 className="size-3.5 animate-spin" />
                      ) : (
                        <Sparkles className="size-3.5" />
                      )}
                      {importingDraft
                        ? "Extrayendo borrador…"
                        : "Generar borrador"}
                    </Button>
                  </div>
                </CardContent>
              </Card>
            )}

            {serverErrors.length > 0 && (
              <Alert variant="destructive">
                <AlertTitle className="text-xs font-semibold">
                  Errores de validación del servidor
                </AlertTitle>
                <AlertDescription>
                  <ul className="list-disc space-y-0.5 pl-4 text-xs">
                    {serverErrors.map((err, i) => (
                      <li key={i}>
                        {err.field ? (
                          <span className="font-mono text-[11px]">
                            {err.field}:{" "}
                          </span>
                        ) : null}
                        {err.message}
                      </li>
                    ))}
                  </ul>
                </AlertDescription>
              </Alert>
            )}

            {serverValidatedOk && serverErrors.length === 0 && (
              <Alert className="border-emerald-500/30 bg-emerald-500/5">
                <CheckCircle2 className="size-4 text-emerald-600" />
                <AlertTitle className="text-xs font-semibold">
                  Validación exitosa
                </AlertTitle>
                <AlertDescription className="text-xs">
                  El perfil cumple con todas las reglas del esquema v2.
                </AlertDescription>
              </Alert>
            )}

            <Tabs value={activeTab} onValueChange={setActiveTab}>
              <TabsList className="flex h-auto w-full flex-wrap justify-start gap-1">
                <TabsTrigger value="personal" className="text-xs">
                  Personal y Resumen
                </TabsTrigger>
                <TabsTrigger value="experience" className="text-xs">
                  Experiencias ({profile.experience.length})
                </TabsTrigger>
                <TabsTrigger value="projects" className="text-xs">
                  Proyectos ({profile.projects.length})
                </TabsTrigger>
                <TabsTrigger value="skills" className="text-xs">
                  Habilidades ({profile.skill_entries.length})
                </TabsTrigger>
                <TabsTrigger value="education" className="text-xs">
                  Educación y Certs
                </TabsTrigger>
                <TabsTrigger value="extra" className="text-xs">
                  Idiomas y Referencias
                </TabsTrigger>
              </TabsList>

              {/* TAB 1: Personal y Resumen */}
              <TabsContent value="personal" className="mt-3 space-y-3">
                <Card>
                  <CardContent className="grid grid-cols-1 gap-3 pt-4 sm:grid-cols-2">
                    <div>
                      <label htmlFor="prof-name" className={LABEL_CLASS}>
                        Nombre completo *
                      </label>
                      <input
                        id="prof-name"
                        type="text"
                        value={profile.personal.name}
                        onChange={(e) => updatePersonal("name", e.target.value)}
                        className={INPUT_CLASS}
                        placeholder="Ej: Ana García"
                      />
                      {fieldError("personal.name") && (
                        <p className="mt-1 text-[11px] text-destructive">
                          {fieldError("personal.name")}
                        </p>
                      )}
                    </div>

                    <div>
                      <label htmlFor="prof-email" className={LABEL_CLASS}>
                        Email *
                      </label>
                      <input
                        id="prof-email"
                        type="email"
                        value={profile.personal.email}
                        onChange={(e) =>
                          updatePersonal("email", e.target.value)
                        }
                        className={INPUT_CLASS}
                        placeholder="ana@ejemplo.com"
                      />
                      {fieldError("personal.email") && (
                        <p className="mt-1 text-[11px] text-destructive">
                          {fieldError("personal.email")}
                        </p>
                      )}
                    </div>

                    <div>
                      <label htmlFor="prof-phone" className={LABEL_CLASS}>
                        Teléfono
                      </label>
                      <input
                        id="prof-phone"
                        type="text"
                        value={profile.personal.phone ?? ""}
                        onChange={(e) =>
                          updatePersonal("phone", e.target.value)
                        }
                        className={INPUT_CLASS}
                        placeholder="+54 9 11 1234-5678"
                      />
                    </div>

                    <div>
                      <label htmlFor="prof-location" className={LABEL_CLASS}>
                        Ubicación
                      </label>
                      <input
                        id="prof-location"
                        type="text"
                        value={profile.personal.location ?? ""}
                        onChange={(e) =>
                          updatePersonal("location", e.target.value)
                        }
                        className={INPUT_CLASS}
                        placeholder="Buenos Aires, Argentina"
                      />
                    </div>

                    <div>
                      <label htmlFor="prof-linkedin" className={LABEL_CLASS}>
                        LinkedIn
                      </label>
                      <input
                        id="prof-linkedin"
                        type="url"
                        value={profile.personal.linkedin ?? ""}
                        onChange={(e) =>
                          updatePersonal("linkedin", e.target.value)
                        }
                        className={INPUT_CLASS}
                        placeholder="https://linkedin.com/in/..."
                      />
                    </div>

                    <div>
                      <label htmlFor="prof-github" className={LABEL_CLASS}>
                        GitHub
                      </label>
                      <input
                        id="prof-github"
                        type="url"
                        value={profile.personal.github ?? ""}
                        onChange={(e) =>
                          updatePersonal("github", e.target.value)
                        }
                        className={INPUT_CLASS}
                        placeholder="https://github.com/..."
                      />
                    </div>

                    <div>
                      <label htmlFor="prof-portfolio" className={LABEL_CLASS}>
                        Portfolio / Web
                      </label>
                      <input
                        id="prof-portfolio"
                        type="url"
                        value={profile.personal.portfolio ?? ""}
                        onChange={(e) =>
                          updatePersonal("portfolio", e.target.value)
                        }
                        className={INPUT_CLASS}
                        placeholder="https://miportfolio.dev"
                      />
                    </div>

                    <div>
                      <label
                        htmlFor="prof-availability"
                        className={LABEL_CLASS}
                      >
                        Disponibilidad
                      </label>
                      <input
                        id="prof-availability"
                        type="text"
                        value={profile.personal.availability ?? ""}
                        onChange={(e) =>
                          updatePersonal("availability", e.target.value)
                        }
                        className={INPUT_CLASS}
                        placeholder="Full-time / Remoto"
                      />
                    </div>

                    <div>
                      <label htmlFor="prof-schema" className={LABEL_CLASS}>
                        Esquema por defecto
                      </label>
                      <select
                        id="prof-schema"
                        value={profile.default_schema ?? "it"}
                        onChange={(e) =>
                          setProfile((prev) => ({
                            ...prev,
                            default_schema: e.target.value as CvSchemaId,
                          }))
                        }
                        className={INPUT_CLASS}
                      >
                        <option value="it">Tecnología / IT</option>
                        <option value="general">General / Primer empleo</option>
                      </select>
                    </div>

                    {!isEditing && (
                      <div>
                        <label htmlFor="prof-filename" className={LABEL_CLASS}>
                          Nombre de archivo (opcional)
                        </label>
                        <input
                          id="prof-filename"
                          type="text"
                          value={filename}
                          onChange={(e) => setFilename(e.target.value)}
                          className={INPUT_CLASS}
                          placeholder="ej: ana-garcia.json"
                        />
                      </div>
                    )}

                    <div className="sm:col-span-2">
                      <label htmlFor="prof-summary" className={LABEL_CLASS}>
                        Resumen base (summary_base) *
                      </label>
                      <Textarea
                        id="prof-summary"
                        value={profile.summary_base}
                        onChange={(e) => {
                          setServerValidatedOk(false);
                          setProfile((prev) => ({
                            ...prev,
                            summary_base: e.target.value,
                          }));
                        }}
                        rows={4}
                        placeholder="Describí tu rol, años de experiencia, tecnologías principales y objetivo profesional..."
                        className="resize-none text-xs"
                      />
                      {fieldError("summary_base") && (
                        <p className="mt-1 text-[11px] text-destructive">
                          {fieldError("summary_base")}
                        </p>
                      )}
                    </div>
                  </CardContent>
                </Card>
              </TabsContent>

              {/* TAB 2: Experiencias */}
              <TabsContent value="experience" className="mt-3 space-y-3">
                <div className="flex items-center justify-between">
                  <p className="text-xs text-muted-foreground">
                    Agregá tus experiencias laborales con responsabilidades y
                    logros medibles.
                  </p>
                  <Button
                    type="button"
                    variant="outline"
                    size="sm"
                    onClick={addExperience}
                    className="h-8 gap-1.5 text-xs"
                  >
                    <Plus className="size-3.5" />
                    Agregar experiencia
                  </Button>
                </div>

                {profile.experience.length === 0 ? (
                  <Card>
                    <CardContent className="py-8 text-center text-xs text-muted-foreground">
                      No hay experiencias cargadas todavía.
                    </CardContent>
                  </Card>
                ) : (
                  profile.experience.map((exp, idx) => (
                    <Card key={idx}>
                      <CardHeader className="flex flex-row items-center justify-between space-y-0 pb-2">
                        <CardTitle className="text-xs font-semibold">
                          Experiencia #{idx + 1}
                          {exp.title ? ` — ${exp.title}` : ""}
                        </CardTitle>
                        <Button
                          type="button"
                          variant="ghost"
                          size="icon"
                          className="size-7 text-muted-foreground hover:text-destructive"
                          onClick={() => removeExperience(idx)}
                          aria-label={`Eliminar experiencia ${idx + 1}`}
                        >
                          <Trash2 className="size-3.5" />
                        </Button>
                      </CardHeader>
                      <CardContent className="space-y-3">
                        <div className="grid grid-cols-1 gap-2.5 sm:grid-cols-2">
                          <div>
                            <label className={LABEL_CLASS}>Empresa *</label>
                            <input
                              type="text"
                              value={exp.company}
                              onChange={(e) =>
                                updateExperience(idx, {
                                  company: e.target.value,
                                })
                              }
                              className={INPUT_CLASS}
                              placeholder="Ej: Acme Corp"
                            />
                            {fieldError(`experience.${idx}.company`) && (
                              <p className="mt-1 text-[11px] text-destructive">
                                {fieldError(`experience.${idx}.company`)}
                              </p>
                            )}
                          </div>
                          <div>
                            <label className={LABEL_CLASS}>Puesto *</label>
                            <input
                              type="text"
                              value={exp.title}
                              onChange={(e) =>
                                updateExperience(idx, { title: e.target.value })
                              }
                              className={INPUT_CLASS}
                              placeholder="Ej: Backend Developer"
                            />
                            {fieldError(`experience.${idx}.title`) && (
                              <p className="mt-1 text-[11px] text-destructive">
                                {fieldError(`experience.${idx}.title`)}
                              </p>
                            )}
                          </div>
                          <div>
                            <label className={LABEL_CLASS}>Inicio *</label>
                            <input
                              type="text"
                              value={exp.start}
                              onChange={(e) =>
                                updateExperience(idx, { start: e.target.value })
                              }
                              className={INPUT_CLASS}
                              placeholder="2022-03"
                            />
                            {fieldError(`experience.${idx}.start`) && (
                              <p className="mt-1 text-[11px] text-destructive">
                                {fieldError(`experience.${idx}.start`)}
                              </p>
                            )}
                          </div>
                          <div>
                            <label className={LABEL_CLASS}>
                              Fin (vacío = Actual)
                            </label>
                            <input
                              type="text"
                              value={exp.end ?? ""}
                              onChange={(e) =>
                                updateExperience(idx, { end: e.target.value })
                              }
                              className={INPUT_CLASS}
                              placeholder="Presente o 2024-11"
                            />
                          </div>
                          <div className="sm:col-span-2">
                            <label className={LABEL_CLASS}>Ubicación</label>
                            <input
                              type="text"
                              value={exp.location ?? ""}
                              onChange={(e) =>
                                updateExperience(idx, {
                                  location: e.target.value,
                                })
                              }
                              className={INPUT_CLASS}
                              placeholder="Remoto / Madrid"
                            />
                          </div>
                        </div>

                        {/* Responsibilities */}
                        <div className="space-y-2 border-t border-border pt-2.5">
                          <div className="flex items-center justify-between">
                            <span className="text-[11px] font-medium text-foreground">
                              Responsabilidades ({exp.responsibilities.length})
                            </span>
                            <Button
                              type="button"
                              variant="ghost"
                              size="sm"
                              className="h-7 gap-1 text-[11px]"
                              onClick={() => {
                                const next: ProfileResponsibility[] = [
                                  ...exp.responsibilities,
                                  { text: "", tags: [] },
                                ];
                                updateExperience(idx, {
                                  responsibilities: next,
                                });
                              }}
                            >
                              <Plus className="size-3" />
                              Agregar
                            </Button>
                          </div>
                          {exp.responsibilities.map((resp, rIdx) => (
                            <div
                              key={rIdx}
                              className="grid grid-cols-1 gap-2 rounded-lg border border-border bg-muted/20 p-2 sm:grid-cols-[1fr_180px_auto]"
                            >
                              <input
                                type="text"
                                value={resp.text}
                                onChange={(e) => {
                                  const next = exp.responsibilities.map(
                                    (r, i) =>
                                      i === rIdx
                                        ? { ...r, text: e.target.value }
                                        : r,
                                  );
                                  updateExperience(idx, {
                                    responsibilities: next,
                                  });
                                }}
                                className={INPUT_CLASS}
                                placeholder="Descripción de la responsabilidad..."
                              />
                              <CommaListInput
                                value={resp.tags}
                                onChange={(tags) => {
                                  const next = exp.responsibilities.map(
                                    (r, i) =>
                                      i === rIdx ? { ...r, tags } : r,
                                  );
                                  updateExperience(idx, {
                                    responsibilities: next,
                                  });
                                }}
                                className={INPUT_CLASS}
                                placeholder="Tags (Python, FastAPI)"
                              />
                              <Button
                                type="button"
                                variant="ghost"
                                size="icon"
                                className="size-9 text-muted-foreground hover:text-destructive"
                                onClick={() => {
                                  updateExperience(idx, {
                                    responsibilities:
                                      exp.responsibilities.filter(
                                        (_, i) => i !== rIdx,
                                      ),
                                  });
                                }}
                                aria-label="Quitar responsabilidad"
                              >
                                <Trash2 className="size-3.5" />
                              </Button>
                            </div>
                          ))}
                        </div>

                        {/* Achievements */}
                        <div className="space-y-2 border-t border-border pt-2.5">
                          <div className="flex items-center justify-between">
                            <span className="text-[11px] font-medium text-foreground">
                              Logros ({exp.achievements.length})
                            </span>
                            <Button
                              type="button"
                              variant="ghost"
                              size="sm"
                              className="h-7 gap-1 text-[11px]"
                              onClick={() => {
                                const next: ProfileAchievement[] = [
                                  ...exp.achievements,
                                  { text: "", tags: [], metrics: [] },
                                ];
                                updateExperience(idx, { achievements: next });
                              }}
                            >
                              <Plus className="size-3" />
                              Agregar
                            </Button>
                          </div>
                          {exp.achievements.map((ach, aIdx) => (
                            <div
                              key={aIdx}
                              className="grid grid-cols-1 gap-2 rounded-lg border border-border bg-muted/20 p-2 sm:grid-cols-[1fr_140px_140px_auto]"
                            >
                              <input
                                type="text"
                                value={ach.text}
                                onChange={(e) => {
                                  const next = exp.achievements.map((a, i) =>
                                    i === aIdx
                                      ? { ...a, text: e.target.value }
                                      : a,
                                  );
                                  updateExperience(idx, { achievements: next });
                                }}
                                className={INPUT_CLASS}
                                placeholder="Logro concreto..."
                              />
                              <CommaListInput
                                value={ach.tags}
                                onChange={(tags) => {
                                  const next = exp.achievements.map((a, i) =>
                                    i === aIdx ? { ...a, tags } : a,
                                  );
                                  updateExperience(idx, { achievements: next });
                                }}
                                className={INPUT_CLASS}
                                placeholder="Tags"
                              />
                              <CommaListInput
                                value={ach.metrics}
                                onChange={(metrics) => {
                                  const next = exp.achievements.map((a, i) =>
                                    i === aIdx ? { ...a, metrics } : a,
                                  );
                                  updateExperience(idx, { achievements: next });
                                }}
                                className={INPUT_CLASS}
                                placeholder="Métricas (ej: 30%)"
                              />
                              <Button
                                type="button"
                                variant="ghost"
                                size="icon"
                                className="size-9 text-muted-foreground hover:text-destructive"
                                onClick={() => {
                                  updateExperience(idx, {
                                    achievements: exp.achievements.filter(
                                      (_, i) => i !== aIdx,
                                    ),
                                  });
                                }}
                                aria-label="Quitar logro"
                              >
                                <Trash2 className="size-3.5" />
                              </Button>
                            </div>
                          ))}
                        </div>
                      </CardContent>
                    </Card>
                  ))
                )}
              </TabsContent>

              {/* TAB 3: Proyectos */}
              <TabsContent value="projects" className="mt-3 space-y-3">
                <div className="flex items-center justify-between">
                  <p className="text-xs text-muted-foreground">
                    Proyectos personales o profesionales con tecnologías y
                    destacados.
                  </p>
                  <Button
                    type="button"
                    variant="outline"
                    size="sm"
                    onClick={addProject}
                    className="h-8 gap-1.5 text-xs"
                  >
                    <Plus className="size-3.5" />
                    Agregar proyecto
                  </Button>
                </div>

                {profile.projects.length === 0 ? (
                  <Card>
                    <CardContent className="py-8 text-center text-xs text-muted-foreground">
                      No hay proyectos cargados todavía.
                    </CardContent>
                  </Card>
                ) : (
                  profile.projects.map((proj, idx) => (
                    <Card key={idx}>
                      <CardHeader className="flex flex-row items-center justify-between space-y-0 pb-2">
                        <CardTitle className="text-xs font-semibold">
                          Proyecto #{idx + 1}
                          {proj.name ? ` — ${proj.name}` : ""}
                        </CardTitle>
                        <Button
                          type="button"
                          variant="ghost"
                          size="icon"
                          className="size-7 text-muted-foreground hover:text-destructive"
                          onClick={() => removeProject(idx)}
                          aria-label={`Eliminar proyecto ${idx + 1}`}
                        >
                          <Trash2 className="size-3.5" />
                        </Button>
                      </CardHeader>
                      <CardContent className="grid grid-cols-1 gap-2.5 sm:grid-cols-2">
                        <div>
                          <label className={LABEL_CLASS}>Nombre *</label>
                          <input
                            type="text"
                            value={proj.name}
                            onChange={(e) =>
                              updateProject(idx, { name: e.target.value })
                            }
                            className={INPUT_CLASS}
                            placeholder="Ej: Sistema de Facturación"
                          />
                          {fieldError(`projects.${idx}.name`) && (
                            <p className="mt-1 text-[11px] text-destructive">
                              {fieldError(`projects.${idx}.name`)}
                            </p>
                          )}
                        </div>
                        <div>
                          <label className={LABEL_CLASS}>Link / Repo</label>
                          <input
                            type="url"
                            value={proj.link ?? ""}
                            onChange={(e) =>
                              updateProject(idx, { link: e.target.value })
                            }
                            className={INPUT_CLASS}
                            placeholder="https://github.com/..."
                          />
                        </div>
                        <div className="sm:col-span-2">
                          <label className={LABEL_CLASS}>Descripción *</label>
                          <Textarea
                            value={proj.description}
                            onChange={(e) =>
                              updateProject(idx, {
                                description: e.target.value,
                              })
                            }
                            rows={2}
                            className="resize-none text-xs"
                            placeholder="Qué resuelve el proyecto y cuál fue tu rol..."
                          />
                          {fieldError(`projects.${idx}.description`) && (
                            <p className="mt-1 text-[11px] text-destructive">
                              {fieldError(`projects.${idx}.description`)}
                            </p>
                          )}
                        </div>
                        <div className="sm:col-span-2">
                          <label className={LABEL_CLASS}>
                            Tecnologías (separadas por coma)
                          </label>
                          <CommaListInput
                            value={proj.technologies}
                            onChange={(technologies) =>
                              updateProject(idx, { technologies })
                            }
                            className={INPUT_CLASS}
                            placeholder="React, TypeScript, PostgreSQL"
                          />
                        </div>
                        <div className="sm:col-span-2">
                          <label className={LABEL_CLASS}>
                            Puntos destacados (uno por línea)
                          </label>
                          <LinesListTextarea
                            value={proj.highlights}
                            onChange={(highlights) =>
                              updateProject(idx, { highlights })
                            }
                            rows={2}
                            className="resize-none text-xs"
                            placeholder="Redujo tiempos de carga en 40%..."
                          />
                        </div>
                      </CardContent>
                    </Card>
                  ))
                )}
              </TabsContent>

              {/* TAB 4: Habilidades */}
              <TabsContent value="skills" className="mt-3 space-y-3">
                <div className="flex items-center justify-between">
                  <p className="text-xs text-muted-foreground">
                    Gestioná tus habilidades con categoría, nivel de evidencia y
                    sinónimos.
                  </p>
                  <Button
                    type="button"
                    variant="outline"
                    size="sm"
                    onClick={addSkillEntry}
                    className="h-8 gap-1.5 text-xs"
                  >
                    <Plus className="size-3.5" />
                    Agregar habilidad
                  </Button>
                </div>

                {profile.skill_entries.length > 0 && (
                  <div className="rounded-lg border border-border bg-muted/20 p-2.5">
                    <div className="flex items-center justify-between gap-2">
                      <span className="text-[11px] font-medium text-muted-foreground">
                        Resumen de habilidades ({profile.skill_entries.length})
                      </span>
                      <Button
                        type="button"
                        variant="ghost"
                        size="sm"
                        onClick={() => setShowSkillsPreview((prev) => !prev)}
                        className="h-6 gap-1 px-2 text-[11px] text-muted-foreground hover:text-foreground"
                        aria-expanded={showSkillsPreview}
                      >
                        {showSkillsPreview ? (
                          <>
                            <ChevronUp className="size-3" />
                            Ocultar
                          </>
                        ) : (
                          <>
                            <ChevronDown className="size-3" />
                            Mostrar
                          </>
                        )}
                      </Button>
                    </div>
                    {showSkillsPreview && (
                      <div className="mt-2 flex flex-wrap gap-1.5">
                        {profile.skill_entries.map((entry, idx) => (
                          <Badge
                            key={idx}
                            variant={
                              entry.proficiency === "proven"
                                ? "default"
                                : "secondary"
                            }
                            className="text-[11px]"
                          >
                            {entry.name || "Sin nombre"} · {entry.category}
                          </Badge>
                        ))}
                      </div>
                    )}
                  </div>
                )}

                {profile.skill_entries.length === 0 ? (
                  <Card>
                    <CardContent className="py-8 text-center text-xs text-muted-foreground">
                      No hay habilidades cargadas todavía.
                    </CardContent>
                  </Card>
                ) : (
                  <div className="space-y-2">
                    {profile.skill_entries.map((entry, idx) => (
                      <Card key={idx}>
                        <CardContent className="grid grid-cols-1 gap-2 pt-3 sm:grid-cols-[1.2fr_1fr_1fr_1.3fr_auto]">
                          <div>
                            <label className={LABEL_CLASS}>Nombre *</label>
                            <input
                              type="text"
                              value={entry.name}
                              onChange={(e) =>
                                updateSkillEntry(idx, { name: e.target.value })
                              }
                              className={INPUT_CLASS}
                              placeholder="TypeScript"
                            />
                            {fieldError(`skill_entries.${idx}.name`) && (
                              <p className="mt-1 text-[11px] text-destructive">
                                {fieldError(`skill_entries.${idx}.name`)}
                              </p>
                            )}
                          </div>
                          <div>
                            <label className={LABEL_CLASS}>Categoría</label>
                            <input
                              type="text"
                              value={entry.category}
                              onChange={(e) =>
                                updateSkillEntry(idx, {
                                  category: e.target.value,
                                })
                              }
                              className={INPUT_CLASS}
                              placeholder="languages / frameworks / tools"
                            />
                          </div>
                          <div>
                            <label className={LABEL_CLASS}>Nivel</label>
                            <select
                              value={entry.proficiency}
                              onChange={(e) =>
                                updateSkillEntry(idx, {
                                  proficiency: e.target
                                    .value as SkillProficiency,
                                })
                              }
                              className={INPUT_CLASS}
                            >
                              <option value="proven">
                                Comprobada (proven)
                              </option>
                              <option value="basic">Básica (basic)</option>
                              <option value="unspecified">
                                Sin especificar
                              </option>
                            </select>
                          </div>
                          <div>
                            <label className={LABEL_CLASS}>
                              Sinónimos (coma)
                            </label>
                            <CommaListInput
                              value={entry.synonyms}
                              onChange={(synonyms) =>
                                updateSkillEntry(idx, { synonyms })
                              }
                              className={INPUT_CLASS}
                              placeholder="TS, Typings"
                            />
                          </div>
                          <div className="flex items-end">
                            <Button
                              type="button"
                              variant="ghost"
                              size="icon"
                              className="size-9 text-muted-foreground hover:text-destructive"
                              onClick={() => removeSkillEntry(idx)}
                              aria-label={`Eliminar habilidad ${idx + 1}`}
                            >
                              <Trash2 className="size-3.5" />
                            </Button>
                          </div>
                        </CardContent>
                      </Card>
                    ))}
                  </div>
                )}
              </TabsContent>

              {/* TAB 5: Educación y Certs */}
              <TabsContent value="education" className="mt-3 space-y-4">
                <div className="space-y-2.5">
                  <div className="flex items-center justify-between">
                    <h3 className="text-xs font-semibold text-foreground">
                      Educación ({profile.education.length})
                    </h3>
                    <Button
                      type="button"
                      variant="outline"
                      size="sm"
                      onClick={addEducation}
                      className="h-8 gap-1.5 text-xs"
                    >
                      <Plus className="size-3.5" />
                      Agregar educación
                    </Button>
                  </div>

                  {profile.education.map((edu, idx) => (
                    <Card key={idx}>
                      <CardContent className="grid grid-cols-1 gap-2.5 pt-3 sm:grid-cols-2">
                        <div>
                          <label className={LABEL_CLASS}>Institución *</label>
                          <input
                            type="text"
                            value={edu.institution}
                            onChange={(e) =>
                              updateEducation(idx, {
                                institution: e.target.value,
                              })
                            }
                            className={INPUT_CLASS}
                            placeholder="Universidad..."
                          />
                          {fieldError(`education.${idx}.institution`) && (
                            <p className="mt-1 text-[11px] text-destructive">
                              {fieldError(`education.${idx}.institution`)}
                            </p>
                          )}
                        </div>
                        <div>
                          <label className={LABEL_CLASS}>
                            Título / Carrera *
                          </label>
                          <input
                            type="text"
                            value={edu.degree}
                            onChange={(e) =>
                              updateEducation(idx, { degree: e.target.value })
                            }
                            className={INPUT_CLASS}
                            placeholder="Ingeniería en Sistemas"
                          />
                          {fieldError(`education.${idx}.degree`) && (
                            <p className="mt-1 text-[11px] text-destructive">
                              {fieldError(`education.${idx}.degree`)}
                            </p>
                          )}
                        </div>
                        <div>
                          <label className={LABEL_CLASS}>Fechas</label>
                          <input
                            type="text"
                            value={edu.dates ?? ""}
                            onChange={(e) =>
                              updateEducation(idx, { dates: e.target.value })
                            }
                            className={INPUT_CLASS}
                            placeholder="2018 - 2023"
                          />
                        </div>
                        <div className="flex items-end gap-2">
                          <div className="flex-1">
                            <label className={LABEL_CLASS}>Ubicación</label>
                            <input
                              type="text"
                              value={edu.location ?? ""}
                              onChange={(e) =>
                                updateEducation(idx, {
                                  location: e.target.value,
                                })
                              }
                              className={INPUT_CLASS}
                              placeholder="Córdoba"
                            />
                          </div>
                          <Button
                            type="button"
                            variant="ghost"
                            size="icon"
                            className="size-9 text-muted-foreground hover:text-destructive"
                            onClick={() => removeEducation(idx)}
                            aria-label={`Eliminar educación ${idx + 1}`}
                          >
                            <Trash2 className="size-3.5" />
                          </Button>
                        </div>
                      </CardContent>
                    </Card>
                  ))}
                </div>

                <div className="space-y-2.5 border-t border-border pt-3">
                  <div className="flex items-center justify-between">
                    <h3 className="text-xs font-semibold text-foreground">
                      Certificaciones ({profile.certifications.length})
                    </h3>
                    <Button
                      type="button"
                      variant="outline"
                      size="sm"
                      onClick={addCertification}
                      className="h-8 gap-1.5 text-xs"
                    >
                      <Plus className="size-3.5" />
                      Agregar certificación
                    </Button>
                  </div>

                  {profile.certifications.map((cert, idx) => (
                    <Card key={idx}>
                      <CardContent className="grid grid-cols-1 gap-2.5 pt-3 sm:grid-cols-2">
                        <div>
                          <label className={LABEL_CLASS}>Nombre *</label>
                          <input
                            type="text"
                            value={cert.name}
                            onChange={(e) =>
                              updateCertification(idx, { name: e.target.value })
                            }
                            className={INPUT_CLASS}
                            placeholder="AWS Certified Developer"
                          />
                          {fieldError(`certifications.${idx}.name`) && (
                            <p className="mt-1 text-[11px] text-destructive">
                              {fieldError(`certifications.${idx}.name`)}
                            </p>
                          )}
                        </div>
                        <div>
                          <label className={LABEL_CLASS}>Emisor</label>
                          <input
                            type="text"
                            value={cert.issuer ?? ""}
                            onChange={(e) =>
                              updateCertification(idx, {
                                issuer: e.target.value,
                              })
                            }
                            className={INPUT_CLASS}
                            placeholder="Amazon Web Services"
                          />
                        </div>
                        <div>
                          <label className={LABEL_CLASS}>Fecha</label>
                          <input
                            type="text"
                            value={cert.date ?? ""}
                            onChange={(e) =>
                              updateCertification(idx, { date: e.target.value })
                            }
                            className={INPUT_CLASS}
                            placeholder="2024"
                          />
                        </div>
                        <div className="flex items-end gap-2">
                          <div className="flex-1">
                            <label className={LABEL_CLASS}>Credencial</label>
                            <input
                              type="url"
                              value={cert.link ?? ""}
                              onChange={(e) =>
                                updateCertification(idx, {
                                  link: e.target.value,
                                })
                              }
                              className={INPUT_CLASS}
                              placeholder="https://..."
                            />
                          </div>
                          <Button
                            type="button"
                            variant="ghost"
                            size="icon"
                            className="size-9 text-muted-foreground hover:text-destructive"
                            onClick={() => removeCertification(idx)}
                            aria-label={`Eliminar certificación ${idx + 1}`}
                          >
                            <Trash2 className="size-3.5" />
                          </Button>
                        </div>
                      </CardContent>
                    </Card>
                  ))}
                </div>
              </TabsContent>

              {/* TAB 6: Idiomas y Referencias */}
              <TabsContent value="extra" className="mt-3 space-y-4">
                <div className="space-y-2.5">
                  <div className="flex items-center justify-between">
                    <h3 className="text-xs font-semibold text-foreground">
                      Idiomas ({profile.languages.length})
                    </h3>
                    <Button
                      type="button"
                      variant="outline"
                      size="sm"
                      onClick={addLanguage}
                      className="h-8 gap-1.5 text-xs"
                    >
                      <Plus className="size-3.5" />
                      Agregar idioma
                    </Button>
                  </div>

                  {profile.languages.map((lang, idx) => (
                    <Card key={idx}>
                      <CardContent className="grid grid-cols-1 gap-2.5 pt-3 sm:grid-cols-[1fr_1fr_auto]">
                        <div>
                          <label className={LABEL_CLASS}>Idioma *</label>
                          <input
                            type="text"
                            value={lang.name}
                            onChange={(e) =>
                              updateLanguage(idx, { name: e.target.value })
                            }
                            className={INPUT_CLASS}
                            placeholder="Inglés"
                          />
                          {fieldError(`languages.${idx}.name`) && (
                            <p className="mt-1 text-[11px] text-destructive">
                              {fieldError(`languages.${idx}.name`)}
                            </p>
                          )}
                        </div>
                        <div>
                          <label className={LABEL_CLASS}>Nivel *</label>
                          <input
                            type="text"
                            value={lang.level}
                            onChange={(e) =>
                              updateLanguage(idx, { level: e.target.value })
                            }
                            className={INPUT_CLASS}
                            placeholder="C1 / Avanzado"
                          />
                          {fieldError(`languages.${idx}.level`) && (
                            <p className="mt-1 text-[11px] text-destructive">
                              {fieldError(`languages.${idx}.level`)}
                            </p>
                          )}
                        </div>
                        <div className="flex items-end">
                          <Button
                            type="button"
                            variant="ghost"
                            size="icon"
                            className="size-9 text-muted-foreground hover:text-destructive"
                            onClick={() => removeLanguage(idx)}
                            aria-label={`Eliminar idioma ${idx + 1}`}
                          >
                            <Trash2 className="size-3.5" />
                          </Button>
                        </div>
                      </CardContent>
                    </Card>
                  ))}
                </div>

                <div className="space-y-2.5 border-t border-border pt-3">
                  <div className="flex items-center justify-between">
                    <h3 className="text-xs font-semibold text-foreground">
                      Referencias ({profile.references.length})
                    </h3>
                    <Button
                      type="button"
                      variant="outline"
                      size="sm"
                      onClick={addReference}
                      className="h-8 gap-1.5 text-xs"
                    >
                      <Plus className="size-3.5" />
                      Agregar referencia
                    </Button>
                  </div>

                  {profile.references.map((ref, idx) => (
                    <Card key={idx}>
                      <CardContent className="grid grid-cols-1 gap-2.5 pt-3 sm:grid-cols-2">
                        <div>
                          <label className={LABEL_CLASS}>Nombre *</label>
                          <input
                            type="text"
                            value={ref.name}
                            onChange={(e) =>
                              updateReference(idx, { name: e.target.value })
                            }
                            className={INPUT_CLASS}
                            placeholder="Carlos López"
                          />
                          {fieldError(`references.${idx}.name`) && (
                            <p className="mt-1 text-[11px] text-destructive">
                              {fieldError(`references.${idx}.name`)}
                            </p>
                          )}
                        </div>
                        <div>
                          <label className={LABEL_CLASS}>Cargo</label>
                          <input
                            type="text"
                            value={ref.role ?? ""}
                            onChange={(e) =>
                              updateReference(idx, { role: e.target.value })
                            }
                            className={INPUT_CLASS}
                            placeholder="Tech Lead"
                          />
                        </div>
                        <div>
                          <label className={LABEL_CLASS}>Empresa</label>
                          <input
                            type="text"
                            value={ref.company ?? ""}
                            onChange={(e) =>
                              updateReference(idx, { company: e.target.value })
                            }
                            className={INPUT_CLASS}
                            placeholder="Acme Corp"
                          />
                        </div>
                        <div className="flex items-end gap-2">
                          <div className="flex-1">
                            <label className={LABEL_CLASS}>Contacto</label>
                            <input
                              type="text"
                              value={ref.contact ?? ""}
                              onChange={(e) =>
                                updateReference(idx, {
                                  contact: e.target.value,
                                })
                              }
                              className={INPUT_CLASS}
                              placeholder="carlos@acme.com / +54..."
                            />
                          </div>
                          <Button
                            type="button"
                            variant="ghost"
                            size="icon"
                            className="size-9 text-muted-foreground hover:text-destructive"
                            onClick={() => removeReference(idx)}
                            aria-label={`Eliminar referencia ${idx + 1}`}
                          >
                            <Trash2 className="size-3.5" />
                          </Button>
                        </div>
                      </CardContent>
                    </Card>
                  ))}
                </div>
              </TabsContent>
            </Tabs>
          </div>
        )}

        <DialogFooter className="shrink-0 items-center justify-between gap-2 border-t border-border pt-3 sm:justify-between">
          <div className="flex items-center gap-2 text-xs text-muted-foreground">
            {allErrors.length > 0 ? (
              <span className="text-destructive">
                {allErrors.length} campo(s) pendiente(s) o con error
              </span>
            ) : (
              <span>Listo para guardar</span>
            )}
          </div>

          <div className="flex flex-wrap items-center gap-2">
            <Button
              type="button"
              variant="outline"
              size="sm"
              onClick={() => void handleValidateServer()}
              disabled={loading || saving || validating}
              className="gap-1.5"
            >
              {validating ? (
                <Loader2 className="size-3.5 animate-spin" />
              ) : (
                <ShieldCheck className="size-3.5" />
              )}
              Validar
            </Button>
            <Button
              type="button"
              variant="ghost"
              size="sm"
              onClick={() => onOpenChange(false)}
              disabled={saving}
            >
              Cancelar
            </Button>
            <Button
              type="button"
              size="sm"
              onClick={() => void handleSave()}
              disabled={loading || saving}
              className="gap-1.5"
            >
              {saving && <Loader2 className="size-3.5 animate-spin" />}
              {saving ? "Guardando…" : "Guardar perfil"}
            </Button>
          </div>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}
