#import "@preview/cv-soft-and-hard:0.1.0": styling, section, entry, subsection

#let data = json("data.json")
#let layout = data.at("layout", default: (:))
#let schema = data.at("schema", default: (:))
#let body-size = layout.at("font_size", default: 10.0) * 1pt
#let leading = layout.at("leading", default: 0.56) * 1em
#let spacing = layout.at("spacing", default: 0.68) * 1em
#let margin-x = layout.at("margin_x", default: 1.45) * 1cm
#let margin-y = layout.at("margin_y", default: 1.15) * 1cm
#let link-color = rgb("#0b4f9c")

#let default-labels = if data.lang == "en" {
  (
    summary: "Summary",
    experience: "Experience",
    projects: "Projects",
    skills: "Skills",
    education: "Education",
    certifications: "Certifications",
    languages: "Languages",
    references: "References",
    availability: "Availability",
    present: "Present",
    credential: "Credential",
  )
} else {
  (
    summary: "Resumen",
    experience: "Experiencia",
    projects: "Proyectos",
    skills: "Habilidades",
    education: "Educación",
    certifications: "Certificaciones",
    languages: "Idiomas",
    references: "Referencias",
    availability: "Disponibilidad",
    present: "Actualidad",
    credential: "Credencial",
  )
}

#let schema-labels = schema.at("labels", default: (:))
#let label-for(key) = schema-labels.at(key, default: default-labels.at(key, default: key))

#let enabled-sections = schema.at(
  "sections",
  default: (
    "summary",
    "experience",
    "projects",
    "skills",
    "education",
    "certifications",
    "languages",
    "references",
  ),
)
#let include-tech-links = schema.at("include_tech_links", default: true)
#let include-availability = schema.at("include_availability", default: false)

#let safe(value) = if value == none { "" } else { str(value) }
#let has(value) = value != none and str(value).trim() != ""

#let link-text(url, fallback) = {
  if not has(url) { "" } else {
    let value = lower(str(url))
    if value.contains("github.") { "GitHub" }
    else if value.contains("gitlab.") { "GitLab" }
    else if value.contains("linkedin.") { "LinkedIn" }
    else { fallback }
  }
}

#let link-label(url, fallback) = link(url)[#text(fill: link-color)[#link-text(url, fallback)]]

#let date-range(start, end) = {
  safe(start) + " – " + if has(end) { safe(end) } else { label-for("present") }
}

#let availability-text = if data.lang == "en" and has(data.personal.at("availability_en", default: none)) {
  data.personal.at("availability_en")
} else {
  data.personal.at("availability", default: none)
}

#set document(author: safe(data.personal.name), title: safe(data.personal.name))
#show: styling

#set page(paper: "a4", margin: (x: margin-x, y: margin-y))
#set text(
  font: ("Libertinus Serif", "New Computer Modern", "Liberation Serif", "DejaVu Serif"),
  size: body-size,
  lang: data.lang,
  ligatures: false,
)
#set par(leading: leading, spacing: spacing * 0.62, justify: true)
#set list(indent: 0.9em, body-indent: 0.45em, spacing: spacing * 0.3)
#show link: set text(fill: link-color)

#let contact-parts = ()
#if has(data.personal.phone) { contact-parts.push([#safe(data.personal.phone)]) }
#if has(data.personal.email) {
  contact-parts.push([#link("mailto:" + safe(data.personal.email))[#safe(data.personal.email)]])
}
#if has(data.personal.linkedin) {
  contact-parts.push([#link(safe(data.personal.linkedin))[LinkedIn]])
}
#if include-tech-links and has(data.personal.github) {
  contact-parts.push([#link(safe(data.personal.github))[GitHub]])
}
#if include-tech-links and has(data.personal.portfolio) {
  contact-parts.push([#link(safe(data.personal.portfolio))[Portfolio]])
}

#align(center)[
  #text(size: body-size * 1.85, weight: "bold")[#safe(data.personal.name)]
  #if has(data.personal.location) [ \ #safe(data.personal.location)]
  #if contact-parts.len() > 0 [ \ #contact-parts.join("  |  ")]
]

#let experiences = data.at("experience", default: ())
#let projects = data.at("projects", default: ())
#let skills = data.at("skills", default: ())
#let education = data.at("education", default: ())
#let certifications = data.at("certifications", default: ())
#let languages = data.at("languages", default: ())
#let references = data.at("references", default: ())

#for sec in enabled-sections [
  #if sec == "summary" and has(data.at("summary", default: "")) [
    #section(label-for("summary"))
    #safe(data.summary)
  ] else if sec == "experience" and experiences.len() > 0 [
    #section(label-for("experience"))
    #for (index, role) in experiences.enumerate() [
      #if index > 0 [ #v(0.25em) ]
      #entry(
        [
          *#safe(role.title)* (_#safe(role.company)_#if has(role.location) [, #safe(role.location)])
        ],
        [_#date-range(role.start, role.end)_],
        description: [
          #for bullet in role.bullets [
            - #safe(bullet)
          ]
        ],
      )
    ]
  ] else if sec == "projects" and projects.len() > 0 [
    #section(label-for("projects"))
    #for (index, item) in projects.enumerate() [
      #if index > 0 [ #v(0.2em) ]
      #entry(
        [
          *#safe(item.name)*
          #if has(item.link) [ — #link-label(item.link, "Repo")]
        ],
        if item.technologies.len() > 0 { [_#safe(item.technologies.join(", "))_] } else { [] },
        description: [
          #if has(item.description) [
            #safe(item.description)
          ]
          #for bullet in item.bullets [
            - #safe(bullet)
          ]
        ],
      )
    ]
  ] else if sec == "skills" and skills.len() > 0 [
    #section(label-for("skills"))
    #let skill-cells = ()
    #for group in skills {
      skill-cells.push(text(safe(group.category), weight: "bold"))
      skill-cells.push([#group.items.map(safe).join(", ")])
    }
    #table(
      align: left,
      columns: (auto, 1fr),
      stroke: none,
      row-gutter: 0pt,
      column-gutter: 8pt,
      inset: (left: 0pt, top: 2pt, bottom: 2pt, right: 0pt),
      ..skill-cells
    )
  ] else if sec == "education" and education.len() > 0 [
    #section(label-for("education"))
    #for (index, edu-item) in education.enumerate() [
      #if index > 0 [ #v(0.2em) ]
      #entry(
        [
          *#safe(edu-item.degree)* \
          #safe(edu-item.institution)#if has(edu-item.location) [, #safe(edu-item.location)]
        ],
        [_#safe(edu-item.dates)_],
        description: if has(edu-item.details) { [#safe(edu-item.details)] } else { none },
      )
    ]
  ] else if sec == "certifications" and certifications.len() > 0 [
    #section(label-for("certifications"))
    #for certification in certifications [
      #entry(
        [
          *#safe(certification.name)*#if has(certification.issuer) [, #safe(certification.issuer)]#if has(certification.link) [ · #link-label(certification.link, label-for("credential"))]
        ],
        [_#safe(certification.date)_],
      )
    ]
  ] else if sec == "languages" and languages.len() > 0 [
    #section(label-for("languages"))
    #for language in languages [
      #entry([*#safe(language.name)*], [#safe(language.level)])
    ]
  ] else if sec == "references" and references.len() > 0 [
    #section(label-for("references"))
    #for item in references [
      #let parts = ()
      #if has(item.at("role", default: none)) { parts.push(safe(item.role)) }
      #if has(item.at("company", default: none)) { parts.push(safe(item.company)) }
      #if has(item.at("contact", default: none)) { parts.push(safe(item.contact)) }
      #entry([*#safe(item.name)*], [#parts.join(" · ")])
    ]
  ]
]

#if include-availability and has(availability-text) [
  #section(label-for("availability"))
  #safe(availability-text)
]
