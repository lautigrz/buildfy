#import "@preview/basic-resume:0.2.10": *

#let data = json("data.json")
#let layout = data.at("layout", default: (:))
#let schema = data.at("schema", default: (:))
#let body-size = layout.at("font_size", default: 10.0) * 1pt
#let leading = layout.at("leading", default: 0.56) * 1em
#let spacing = layout.at("spacing", default: 0.72) * 1em
#let margin-x = layout.at("margin_x", default: 1.35) * 1cm
#let margin-y = layout.at("margin_y", default: 1.15) * 1cm
#let accent = "#1e3a5f"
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
  dates-helper(
    start-date: safe(start),
    end-date: if has(end) { safe(end) } else { label-for("present") },
  )
}

#let availability-text = if data.lang == "en" and has(data.personal.at("availability_en", default: none)) {
  data.personal.at("availability_en")
} else {
  data.personal.at("availability", default: none)
}

#let extra-links = ()
#if has(data.personal.linkedin) {
  extra-links.push(link(data.personal.linkedin)[LinkedIn])
}
#if include-tech-links and has(data.personal.github) {
  extra-links.push(link(data.personal.github)[GitHub])
}
#if include-tech-links and has(data.personal.portfolio) {
  extra-links.push(link(data.personal.portfolio)[Portfolio])
}

#show: resume.with(
  author: safe(data.personal.name),
  location: safe(data.personal.location),
  email: safe(data.personal.email),
  phone: safe(data.personal.phone),
  accent-color: accent,
  font: ("New Computer Modern", "Libertinus Serif", "Liberation Serif", "Times New Roman"),
  paper: "a4",
  author-font-size: body-size * 1.85,
  font-size: body-size,
  lang: data.lang,
  author-position: left,
  personal-info-position: left,
)

#set par(leading: leading, spacing: spacing * 0.65, justify: true)
#set list(indent: 0.9em, body-indent: 0.45em, spacing: spacing * 0.35)
#show link: set text(fill: link-color)

#if extra-links.len() > 0 [
  #v(-0.4em)
  #extra-links.join("  |  ")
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
    #for (index, role) in experiences.enumerate() [
      #if index > 0 [ #v(0.25em) ]
      #work(
        title: safe(role.title),
        company: safe(role.company),
        location: safe(role.location),
        dates: date-range(role.start, role.end),
      )
      #for bullet in role.bullets [
        - #safe(bullet)
      ]
    ]
  ] else if sec == "projects" and projects.len() > 0 [
    == #label-for("projects")
    #for (index, item) in projects.enumerate() [
      #if index > 0 [ #v(0.2em) ]
      #project(
        name: [
          #safe(item.name)
          #if has(item.link) [ — #link-label(item.link, "Repo")]
        ],
        dates: if item.technologies.len() > 0 {
          text(style: "italic", size: body-size * 0.92)[#safe(item.technologies.join(", "))]
        } else {
          ""
        },
      )
      #if has(item.description) [
        #safe(item.description)
      ]
      #for bullet in item.bullets [
        - #safe(bullet)
      ]
    ]
  ] else if sec == "skills" and skills.len() > 0 [
    == #label-for("skills")
    #for group in skills [
      - *#safe(group.category)*: #group.items.map(safe).join(", ")
    ]
  ] else if sec == "education" and education.len() > 0 [
    == #label-for("education")
    #for (index, edu-item) in education.enumerate() [
      #if index > 0 [ #v(0.2em) ]
      #edu(
        institution: safe(edu-item.institution),
        location: safe(edu-item.location),
        dates: safe(edu-item.dates),
        degree: safe(edu-item.degree),
        consistent: true,
      )
      #if has(edu-item.details) [
        #safe(edu-item.details)
      ]
    ]
  ] else if sec == "certifications" and certifications.len() > 0 [
    == #label-for("certifications")
    #for certification in certifications [
      #certificates(
        name: safe(certification.name),
        issuer: [
          #safe(certification.issuer)
          #if has(certification.link) [ · #link-label(certification.link, label-for("credential"))]
        ],
        date: safe(certification.date),
      )
      #linebreak()
    ]
  ] else if sec == "languages" and languages.len() > 0 [
    == #label-for("languages")
    #for language in languages [
      #generic-one-by-two(
        left: strong(safe(language.name)),
        right: safe(language.level),
      )
    ]
  ] else if sec == "references" and references.len() > 0 [
    == #label-for("references")
    #for item in references [
      #let parts = ()
      #if has(item.at("role", default: none)) { parts.push(safe(item.role)) }
      #if has(item.at("company", default: none)) { parts.push(safe(item.company)) }
      #if has(item.at("contact", default: none)) { parts.push(safe(item.contact)) }
      - *#safe(item.name)*: #parts.join(" · ")
    ]
  ]
]

#if include-availability and has(availability-text) [
  == #label-for("availability")
  #safe(availability-text)
]
