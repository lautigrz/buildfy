///////////////////////////////
// silver-dev-cv.typ
// A CV template for software engineer by Gabriel Benmergui
// Copyright (c) 2024
// Author:  Gabriel Benmergui
// License: MIT
// Version: 1.0.2
// Date:    2024-10-29
// Email:   gabriel@silver.dev
///////////////////////////////

#set document(author: "silver", title: "Silver dev CV")

// Define the colour scheme
#let date-colour = rgb("#666666")
#let primary-colour = rgb("#000000")
#let headings-colour  = rgb("#2b2b2b")
#let subheadings-colour  = rgb("#333333")
#let link-colour = rgb("#0b4f9c")

#let sectionsep = {
  [#v(0.5pt)]
}

#let subsectionsep = {
  [#v(0.5pt)]
}

// Section Headings (Education, Experience, etc)
#let section(title, size: 11pt) = block(above: 0.6em, below: 0.25em)[
  #text(size + 1pt, fill: headings-colour, weight: "bold")[#upper[#title]]
  #v(-0.12em, weak: false)
  #line(length: 100%, stroke: 0.6pt + headings-colour)
]

// Subsection Headings (institution, Company, etc)
#let subsection(content, size: 11pt) = {
  text(size, fill: subheadings-colour , weight: "bold")[#content]
}

// Education part
#let education(institution: "", major: "", date: "", location: "", description: "", size: 11pt) = {
  text(size, fill: subheadings-colour , weight: "bold")[#institution, #location]
  h(1fr)
  text(size, style: "italic", fill: headings-colour , weight: "regular")[#date \ ]
  text(size, style: "italic", fill: subheadings-colour , weight: "medium")[#major \ ]
  if description != [] or description != "" {
    text(size, fill: primary-colour, weight: "regular")[#description]
  }
}

// Projects
#let project(title: "", description: "", date: "", size: 11pt) = {
  text(size, fill: subheadings-colour , weight: "semibold")[#title ]
  if date != [] or date != "" {
    h(1fr)
    text(size, fill: headings-colour , weight: "medium")[#date \ ]
  } else {
    [\ ]
  }
  if description != [] or description != "" {
    v(0.12em)
    text(size, fill: primary-colour, weight: "light")[#description ]
  }
}

// Description of a job, degree, etc
#let descript(content, size: 11pt) = {
  text(size, fill: subheadings-colour , weight: "regular")[#content ]
}

// Job title
#let job(position: "", institution: "", location: "", date: "", description: "", size: 11pt) = {
  text(size, fill: subheadings-colour , weight: "semibold")[#position]
  h(1fr)
  text(size, style: "italic", fill: headings-colour , weight: "regular")[#location \ ]
  text(size, style: "italic", fill: subheadings-colour , weight: "medium")[#institution]
  h(1fr)
  text(size, style: "italic", fill: headings-colour , weight: "regular")[#date]
  if description != [] or description != "" {
    v(0.18em)
    text(size, fill: primary-colour, weight: "regular")[#description]
  }
}

// Details
#let info(content, size: 11pt) = {
  text(size, fill: primary-colour, weight: "light")[#content\ ]
}

#let oneline-title-item(title: "", content: "", size: 11pt) = {
  text(size, fill: subheadings-colour , weight: "bold")[#title: ]
  text(size, fill: primary-colour, weight: "light")[#content \ ]
}

#let oneline-two(entry1: "", entry2: "", size: 11pt) = {
  text(size, fill: subheadings-colour , weight: "regular")[#entry1]
  h(1fr)
  text(size, fill: primary-colour, weight: "regular")[#entry2 \ ]
}

#let twoline-item(entry1: none, entry2: none, entry3: none, entry4: none, description: none, size: 11pt) = {
  text(size, fill: subheadings-colour , weight: "semibold")[#entry1]
  if entry2 != none {
    h(1fr)
    text(size, style: "italic", fill: headings-colour , weight: "regular")[#entry2 \ ]
  }
  if entry3 != [] or entry3 != "" != none {
    text(size, style: "italic", fill: subheadings-colour , weight: "medium")[#entry3]
  }
  if entry4 != none {
    h(1fr)
    text(size, style: "italic", fill: headings-colour , weight: "regular")[#entry4 \ ]
  }
  if description != [] or description != "" {
    text(size, fill: primary-colour, weight: "regular")[#description]
  }
}

#let award(award: "", institution: "", date: "", size: 11pt) = {
  [#text(size, fill: primary-colour, weight: "medium")[#award,] #text(
      size,
      fill: primary-colour,
      weight: "regular",
    )[#emph(institution)] #h(1fr) #text(size, fill: primary-colour, weight: "regular")[#emph(date)\ ]]
}

#let display(contacts, size: 11pt) = {
  set text(size - 1pt, fill: headings-colour, weight: "regular")
  contacts
    .map(contact => {
        if ("link" in contact) {
          if contact.text == "LinkedIn" or contact.text == "GitHub" {
            link(contact.link)[#text(fill: link-colour)[#contact.text]]
          } else {
            link(contact.link)[#contact.text]
          }
        } else {
          [#contact.text]
        }
      })
    .join(" | ")
}


#let cv(
  font-type: "Times New Roman",
  body-size: 11pt,
  margin-x: 1.25cm,
  margin-y-top: 1cm,
  margin-y-bottom: 1cm,
  leading: 0.65em,
  spacing: 1em,
  continue-header: "false",
  name: "",
  address: "",
  lastupdated: "true",
  pagecount: "true",
  date: none,
  contacts: (),
  mainbody,
) = {
  set text(font: font-type, weight: "regular")
  set cite(form: "full")
  set par(leading: leading, spacing: spacing)

  if date == none {
    let date = [#datetime.today().display()]
  }

  // last update
  let lastupdate(lastupdated, date) = {
    if lastupdated == "true" {
      set text(8pt, style: "italic", fill: primary-colour, weight: "light")
      [Last updated: #date]
    }
  }

  set page(footer: [
    #lastupdate(lastupdated, date)
    #h(1fr)
    #text(9pt, style: "italic", fill: primary-colour, weight: "light")[#name]
    #h(1fr)
  ])

  if continue-header == "true" {
    set page(
      margin: (
        left: margin-x,
        right: margin-x,
        top: margin-y-top + 1.5cm,
        bottom: margin-y-bottom + 0.5cm,
      ),
      header: {
        text(
          body-size + 9pt,
          fill: primary-colour,
          weight: "bold",
          top-edge: "baseline",
          bottom-edge: "baseline",
          baseline: body-size,
        )[#align(center, [#name])]
        // address
        if address != none {
          v(0.3em, weak: false)
          text(
            body-size,
            fill: primary-colour,
            weight: "regular",
            top-edge: "baseline",
            bottom-edge: "baseline",
            baseline: 2pt,
          )[#align(center, [#address])]
        }
        v(0.2em, weak: false)
        align(center)[#display(contacts, size: body-size)]
      },
      header-ascent: 1em,
    )
    mainbody
  } else {
    set page(margin: (
      left: margin-x,
      right: margin-x,
      top: margin-y-top,
      bottom: margin-y-bottom,
    ))
    text(
      body-size + 9pt,
      fill: primary-colour,
      weight: "bold",
      top-edge: "baseline",
      bottom-edge: "baseline",
      baseline: body-size,
    )[#align(center, [#name])]
    // address
    if address != none {
      v(0.5em, weak: false)
      text(
        body-size,
        fill: primary-colour,
        weight: "regular",
        top-edge: "baseline",
        bottom-edge: "baseline",
        baseline: 2pt,
      )[#align(center, [#address])]
    }
    v(0.2em, weak: false)
    align(center)[#display(contacts, size: body-size)]
    // line(length: 100%, stroke: 0.5pt + primary-colour)
    mainbody
  }
  //Main Body
}
