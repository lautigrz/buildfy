#import "@preview/acorn-resume:0.1.0": *

#let data = json("data.json")
#let layout = data.at("layout", default: (:))
#let schema = data.at("schema", default: (:))
#let body-size = layout.at("font_size", default: 10.0) * 1pt
#let leading = layout.at("leading", default: 0.55) * 1em
#let spacing = layout.at("spacing", default: 0.65) * 1em
#let margin-x = layout.at("margin_x", default: 1.4) * 1cm
#let margin-y = layout.at("margin_y", default: 1.2) * 1cm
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

#let safe(value) = if value == none { "" } else { str(value).trim() }
#let has(value) = safe(value) != ""
#let date-range(start, end) = {
  let s = safe(start)
  let e = if has(end) { safe(end) } else { label-for("present") }
  if s != "" and e != "" { s + " – " + e } else if s != "" { s } else { e }
}

#let availability-text = if data.lang == "en" and has(data.personal.at("availability_en", default: none)) {
  safe(data.personal.availability_en)
} else {
  safe(data.personal.at("availability", default: none))
}

#show: resume.with(
  author: safe(data.personal.name),
  font: ("Calibri", "Carlito", "Segoe UI", "Liberation Sans"),
  font-size: body-size,
  link-style: (
    color: link-color,
    underline: false,
  ),
  margin: (
    x: margin-x,
    y: margin-y,
  ),
)

#set page(paper: "a4", margin: (x: margin-x, y: margin-y))
#set text(lang: data.lang)
#set par(leading: leading, spacing: spacing)
#show heading.where(level: 1): set text(size: body-size * 2.1, tracking: 0.6pt)
#show heading.where(level: 2): it => [
  #v(spacing * 0.55)
  #set text(size: body-size * 1.08, weight: "bold")
  #upper(it.body)
  #v(-0.55em)
  #line(length: 100%, stroke: 0.6pt)
  #v(0.2em)
]

#let contact-parts = ()
#if has(data.personal.at("location", default: none)) {
  contact-parts.push([#safe(data.personal.location)])
}
#if has(data.personal.at("phone", default: none)) {
  contact-parts.push([#link("tel:" + safe(data.personal.phone))[#safe(data.personal.phone)]])
}
#if has(data.personal.email) {
  contact-parts.push([#link("mailto:" + safe(data.personal.email))[#safe(data.personal.email)]])
}
#if has(data.personal.at("linkedin", default: none)) {
  contact-parts.push([#link(safe(data.personal.linkedin))[LinkedIn]])
}
#if include-tech-links and has(data.personal.at("github", default: none)) {
  contact-parts.push([#link(safe(data.personal.github))[GitHub]])
}
#if include-tech-links and has(data.personal.at("portfolio", default: none)) {
  contact-parts.push([#link(safe(data.personal.portfolio))[Portfolio]])
}

#align(center)[
  = #safe(data.personal.name)
  #v(-0.35em)
  #text(size: body-size * 0.94)[#contact-parts.join(" | ")]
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
    == #label-for("summary")
    #safe(data.summary)
  ] else if sec == "experience" and experiences.len() > 0 [
    == #label-for("experience")
    #for role in experiences [
      #exp(
        role: safe(role.title),
        date: date-range(role.start, role.at("end", default: none)),
        organization: safe(role.company),
        location: if has(role.at("location", default: none)) { safe(role.location) } else { none },
        details: [
          #for bullet in role.bullets [
            - #safe(bullet)
          ]
        ],
      )
    ]
  ] else if sec == "projects" and projects.len() > 0 [
    == #label-for("projects")
    #for item in projects [
      #let link-val = safe(item.at("link", default: none))
      #let is-gh = lower(link-val).contains("github.com")
      #project(
        name: safe(item.name),
        technologies: item.technologies.map(safe),
        repo-url: if link-val != "" and is-gh { link-val } else { none },
        live-url: if link-val != "" and not is-gh { link-val } else { none },
        details: [
          #if has(item.at("description", default: none)) [
            #safe(item.description)
          ]
          #for bullet in item.bullets [
            - #safe(bullet)
          ]
        ],
      )
    ]
  ] else if sec == "skills" and skills.len() > 0 [
    == #label-for("skills")
    #for (idx, group) in skills.enumerate() [
      #block(below: if idx < skills.len() - 1 { 0.35em } else { 0pt })[
        *#safe(group.category):* #group.items.map(safe).join(", ")
      ]
    ]
  ] else if sec == "education" and education.len() > 0 [
    == #label-for("education")
    #for edu-item in education [
      #edu(
        degree: safe(edu-item.degree),
        date: safe(edu-item.at("dates", default: none)),
        institution: safe(edu-item.institution),
        location: if has(edu-item.at("location", default: none)) { safe(edu-item.location) } else { none },
      )
      #if has(edu-item.at("details", default: none)) [
        - #safe(edu-item.details)
      ]
    ]
  ] else if sec == "certifications" and certifications.len() > 0 [
    == #label-for("certifications")
    #for cert in certifications [
      #grid(
        columns: (1fr, auto),
        gutter: 8pt,
        [
          *#safe(cert.name)*#if has(cert.at("issuer", default: none)) [, #safe(cert.issuer)]#if has(cert.at("link", default: none)) [ · #link(safe(cert.link))[#label-for("credential")]]
        ],
        align(right, safe(cert.at("date", default: none))),
      )
    ]
  ] else if sec == "languages" and languages.len() > 0 [
    == #label-for("languages")
    #for (idx, language) in languages.enumerate() [
      #block(below: if idx < languages.len() - 1 { 0.3em } else { 0pt })[
        *#safe(language.name):* #safe(language.level)
      ]
    ]
  ] else if sec == "references" and references.len() > 0 [
    == #label-for("references")
    #for (idx, item) in references.enumerate() [
      #let parts = ()
      #if has(item.at("role", default: none)) { parts.push(safe(item.role)) }
      #if has(item.at("company", default: none)) { parts.push(safe(item.company)) }
      #if has(item.at("contact", default: none)) { parts.push(safe(item.contact)) }
      #block(below: if idx < references.len() - 1 { 0.3em } else { 0pt })[
        *#safe(item.name):* #parts.join(" · ")
      ]
    ]
  ]
]

#if include-availability and has(availability-text) [
  == #label-for("availability")
  #safe(availability-text)
]
