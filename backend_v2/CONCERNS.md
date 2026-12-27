# TAARS Backend v2: Concerns and edge cases

Known problems and open questions, to resolve later. The PRD holds decisions and TASKS.md holds the order of work. This file only records what still needs attention.

**Priority:** High = could show visitors something wrong or private. Medium = an owner would notice. Low = tidiness.

When one is resolved, delete its row. Git keeps the history.

## Facts and links (1.13)
| # | Priority | Concern | Possible fix | When |
|---|---|---|---|---|
| 1 | Medium | Summaries from the model are not checked against the document. The owner sees and can edit them at review, but may not read each one. | Compare with the source text | 3.x |
| 3 | High | Only the prompt keeps contact, health and similar details out of facts. | Code-level flags | 5.1 |
| 4 | Medium | An achievement's source block is taken on trust, because achievements are often reworded. | Ask the model for a short exact quote and check it | 3.x |
| 5 | Medium | Outside resumes, a skill is checked against the whole document. With several projects in one file, a skill can land on the wrong one. | Check against the project's own section | 4.3 |
| 6 | Medium | A long document is read in pieces. An entry cut between two pieces loses context, and the same fact can be stored twice if its dates differ. | Cut before headings; overlap pieces | 4.3 |
| 7 | Medium | Dropped facts are only logged. The owner never learns something was left out. | Show them at review | 5.x |
| 8 | Medium | Each URL is stored once, on its first appearance. If two projects share a link, the second doesn't get it. | Store one row per appearance | 2.8 |
| 9 | Medium | The real model has only been tried on very short samples. | Eval set with realistic documents | 3.x |
| 30 | Medium | A resume fact's employer must be written in that entry. When one company name covers two roles without a heading, the second role loses it. | Look back to the company line above | 4.3 |
| 31 | Low | Dates written as `'21` or in another language are dropped, and a month in a range such as "Jun - Aug 2021" is reduced to the year. | Read more date formats | 4.3 |
| 32 | Low | A shortened title still passes: "Engineer" is found inside "Senior Engineer". | Compare with the whole title line | 4.3 |

## Review and approval (1.15)
| # | Priority | Concern | Possible fix | When |
|---|---|---|---|---|
| 36 | High | Excluding a passage hides it, and the facts and links sourced in it. The same information stated elsewhere, a heading in another chunk's context, or a summary can still go live. | Show the owner where else it appears | 5.1 |
| 37 | Medium | Editing a passage doesn't update the facts taken from it. A corrected chunk can sit beside an uncorrected fact. | Flag facts whose source changed | 5.x |
| 38 | Medium | Processing a document again discards the owner's edits and exclusions, and withdraws approval. | Keep edits across reruns | 5.x |
| 39 | Medium | The owner can't correct the document type, though the PRD says they can. It affects chunking, so changing it means processing again. | Add to review, with reprocessing | 5.x |
| 40 | Low | Items can't be added by hand, for example a job the model missed. | Add endpoints | 5.x |

## Versions (1.16b)
| # | Priority | Concern | Possible fix | When |
|---|---|---|---|---|
| 41 | High | Exclusions and edits don't carry over to a new version. Something hidden before, such as a salary line, goes live again unless the owner excludes it again. | Re-apply exclusions to matching text, or warn before approval | 5.1 |
| 42 | Low | A document's ID changes when its new version is approved. Anything that saved the old ID, such as conversation evidence, won't find it. | Keep a stable ID if something needs it | 3.x |

## Model switch
| # | Priority | Concern | Possible fix | When |
|---|---|---|---|---|
| 89 | Medium | With gpt-6-luna, one run said nothing was found for "What is Parcel Tracker?" although a passage describes it. Research alone, and five more full runs, found it. | Watch for it with real documents; add to the evals | 3.x |
| 90 | High | A project named on its own ("What is MARS?") is labelled unrelated and refused, because the question-analysis step does not know the owner's project names. "Tell me about Amrut's MARS project" is answered. | Give that step the owner's project and organisation names | Before evals |
| 91 | Low | Failed logins are counted in one process's memory, so a restart clears them, and behind a proxy every visitor shares one address. | Count in Valkey and trust the proxy's address header | 6.2 |
| 92 | Low | After a field is unshared, earlier answers in the same conversation still hold its value, and they are sent to the model as history. | Drop history that cites a withdrawn source | 6.3 |
| 93 | Medium | An owner's answer is not checked for protected or salary details, so one could surface under an ordinary question. | Warn the owner when saving | 5.1 |
| 94 | High | The login lockout is switched off in the local `.env` (`LOGIN_THROTTLE=false`). That line must not reach a deployed server. | Leave it unset when deploying, and check | 6.6 |
| 95 | Medium | Only the section a left-out fact came from is shown. The same wrong wording elsewhere, such as in a summary or a heading above the section, is not found. | Search the other sections for the differing values; let headings be edited | 6 |
| 96 | Medium | A follow-up such as "tell me more" is counted and grouped as typed, without the question before it. | Group by the question as rewritten by the analyze step | 6 |
| 97 | Medium | The owner is shown visitors' questions, which may hold names or contact details, with no notice to visitors or retention limit yet (O5). | Decide retention and notice | 6 |

## Milestone check (2.11)
| # | Priority | Concern | Possible fix | When |
|---|---|---|---|---|
| 87 | High | With tracing on, questions, passages and answers are stored by LangSmith, unmasked and with no retention limit set. | Decide masking and retention before tracing real visitors | 6.3 |
| 88 | Medium | In the traced example the answer began after about 4 seconds, at the edge of the 4-second target, with two research loops of up to 3 seconds each. | Measure across the eval set; fewer model calls in research | 3.x, 4.x |

## Rate limits (2.10)
| # | Priority | Concern | Possible fix | When |
|---|---|---|---|---|
| 82 | High | No cap per owner, so many addresses can still run up a large bill. | Daily spending cap | 6.2 |
| 83 | High | Behind a proxy, every visitor has the proxy's address and they would share one limit of 30. | Set uvicorn's trusted proxy addresses when deploying | Before deploying |
| 84 | Low | People behind one office or mobile network share a limit. | Raise the limit if it happens | Later |
| 85 | Low | In-memory counts are per API process and reset on restart, which only matters while Valkey is down. | Fine for one process | 6.1 |
| 86 | Low | While Valkey is down, a warning is logged for every question. | Log it once a minute | Later |

## Source popup (2.9b)
| # | Priority | Concern | Possible fix | When |
|---|---|---|---|---|
| 79 | High | The popup shows document text as written, so a cited section can show phone numbers or personal details that the answer wouldn't state. The neighbouring passages show too. | Sensitive-content flags; review before approving | 5.1 |
| 80 | Medium | The widget has no automated tests, and has four older type errors. | Add tests when it next changes | Later |
| 81 | Low | A fact whose text is in no passage opens as "not available". | Fall back to the fact's own source line | Later |

## Chat endpoint (2.9)
| # | Priority | Concern | Possible fix | When |
|---|---|---|---|---|
| 75 | Medium | The widget sends the question, session ID and key in the URL, so server and proxy access logs record what visitors asked. | Keep queries out of logs; move the widget to POST | 6.x |
| 76 | Medium | v1's widget sends a visitor's name and email after its identity form. v2 ignores them and keeps no leads. | Decide whether v2 needs lead capture | Before switching over |
| 77 | Low | A visitor who closes the chat mid-answer leaves no saved turn. | Save what was written | Later |

## Citations and links (2.8)
| # | Priority | Concern | Possible fix | When |
|---|---|---|---|---|
| 67 | Medium | Email addresses and phone numbers in an answer are kept out by the prompt only. | Strip them like links, unless the owner allows contact details | 5.x |
| 68 | Low | A made-up bare domain ending in something like .io or .ai is let through, so that names such as socket.io survive. It isn't clickable. | Revisit if evals show it | 3.3 |
| 70 | Low | A source from a passage is titled with its document and headings, which visitors will see. | Friendlier titles | 2.9 |
| 71 | Low | When an address is stripped from a gap sentence, what's left can read oddly, such as "Is their code at?". | Reword gap sentences that lost text | 5.x |
| 72 | Medium | The gap log has no size limit and repeats aren't grouped. Nothing shows it to the owner yet. | Grouped gap report | 5.x |
| 73 | Medium | One test failed once during 2.8 and the name wasn't captured. It didn't recur in 21 runs. A guess: the graph test that expects three branches to overlap within 0.05 seconds, since that run was slower than usual. | Keep the full output next time; make that test wait for all three instead of timing them | Next time it fails |

## Compose (2.7)
| # | Priority | Concern | Possible fix | When |
|---|---|---|---|---|
| 63 | High | Nothing checks the written sentences against the evidence. In one live run the model said a side project was built at an employer. A prompt rule fixed that case only. | Eval cases for misattribution and overstatement | 3.3 |
| 65 | Low | Code-written sentences come after the model's text, not in the order asked, and are always in English. | Revisit after trying it in the widget | 2.9 |

## Research (2.6)
| # | Priority | Concern | Possible fix | When |
|---|---|---|---|---|
| 59 | High | Code checks that cited evidence exists, not that it supports the answer. The verdict is the model's word. | Eval cases for unsupported claims | 3.3 |
| 60 | Medium | A part took up to 11 seconds on the free model, before any answer text. | Measure, then a smaller model or fewer calls | 4.x |
| 61 | Medium | A reply with no readable verdict marks the part failed, even if the tools found good evidence. | Retry once, if evals show it happens | 3.3 |
| 62 | Medium | Document text reaches the model as tool results, so a document could try to steer the verdict. | Injection cases in the evals | 3.2 |

## Analyze and scope (2.5)
| # | Priority | Concern | Possible fix | When |
|---|---|---|---|---|
| 55 | High | The model's label is the only thing that keeps protected questions out. It was right on a handful of made-up ones, against a target of 100%. | Eval set of protected and manipulation questions | 3.2 |
| 57 | Medium | If the model leaves out part of a question, nothing notices. | Eval compound questions | 3.2 |
| 58 | Low | Career questions that mention a sensitive subject may be declined, such as "Did they study religion or politics?" | Add to the evals before changing the prompt | 3.2 |

## Answer graph (2.4)
| # | Priority | Concern | Possible fix | When |
|---|---|---|---|---|

## Conversations (2.3)
| # | Priority | Concern | Possible fix | When |
|---|---|---|---|---|
| 50 | High | Anyone with the public widget key who learns another visitor's session ID gets that conversation as history. | Server-issued, signed session IDs | 6.2 |
| 51 | High | Visitor questions are kept with no time limit and no notice to visitors (PRD O5). | Retention and notice | 6.3 |
| 52 | Medium | Past answers are replayed as history, so text the owner has since excluded or deleted can reappear in that conversation. | Drop turns whose evidence is no longer live | 2.8 |

## Lookups (2.2)
| # | Priority | Concern | Possible fix | When |
|---|---|---|---|---|
| 46 | High | If two documents give different dates or titles for one job, both count, which can overstate experience. | Flag conflicts for the owner | 5.2 |
| 47 | Medium | A skill counts for a job only if the model recorded it from that entry, so experience is often understated. A skill used but not written there counts for nothing. | Let the owner add skills at review | 5.x |
| 48 | Medium | Experience in a role matches words in the job title, so "leadership" doesn't match "Team Lead". | Let the research step try other titles | 2.6 |
| 49 | Low | Skill aliases are a short fixed list. | Extend from eval failures | 4.3 |

## Search (2.1)
| # | Priority | Concern | Possible fix | When |
|---|---|---|---|---|
| 43 | Medium | Meaning alone ranks short chunks poorly. "Have they ever managed people?" put "Led a team of four" third, behind an unrelated job. | Reranker | 4.1 |
| 44 | Medium | A resume entry's job title and employer are in the chunk's context, not its text, so the model embeds them only as a prefix. | Test whether repeating them helps | 4.3 |
| 45 | Low | Search always returns something, even for a question nothing answers. The next step must judge whether it is relevant. | Research step judges evidence | 2.6 |

## Index (1.14)
| # | Priority | Concern | Possible fix | When |
|---|---|---|---|---|
| 33 | Medium | Chunks don't record which model made their vector. Changing to another model of the same size would silently mix vectors that can't be compared. | Store the model name, and search only matching chunks | Before changing models |
| 34 | Medium | Keyword search uses English word rules and handles names such as `C++` and `C#` poorly. Fact lookups now match them exactly, but passage search doesn't. | Add exact name matching to search | 4.3 |
| 35 | Low | A retry after a late failure calls every model again, including embeddings. | Save each step's result | 6.5 |

## Chunking (1.12)
| # | Priority | Concern | Possible fix | When |
|---|---|---|---|---|
| 10 | Medium | Jobs without headings are separated by guesswork (a paragraph after bullets, or a second dated line). Unusual layouts can merge or split entries. | Test more real exports | 4.3 |
| 11 | Medium | Resume section titles are recognized from a fixed English list. Others, such as "Where I've worked", are missed. | Extend the list, or let the model label titles | 4.3 |
| 12 | Low | In Word files without a styled name, chunk context uses the filename. | Treat a resume's first line as the name | 4.3 |

## Parsing (1.8 to 1.10)
| # | Priority | Concern | Possible fix | When |
|---|---|---|---|---|
| 14 | High | Invisible text in a PDF is read like normal text, so hidden content could reach facts and answers. | Skip invisible or background-colored text | 5.1 |
| 15 | Medium | Scanned pages in a partly scanned PDF are skipped without a warning. | Warn at review; OCR later | 5.x |
| 16 | Medium | PDF headings and columns are guessed from font size and position. | Test more real exports | 4.3 |
| 17 | Medium | PDF tables are read line by line. | Table extraction | 4.3 |
| 18 | Low | Markdown front matter is not handled. PDF text keeps line breaks mid-sentence. | Strip and rejoin | 4.3 |

## Uploads, jobs and accounts
| # | Priority | Concern | Possible fix | When |
|---|---|---|---|---|
| 19 | High | No task covers revoking or replacing API keys. A leaked key stays valid. | Add a task | Milestone 6 |
| 20 | Low | Re-uploading a failed file returns the failed document. The owner has to delete it first, then upload again. | Retry on re-upload | 5.x |
| 21 | Medium | Documents processed before a step existed are never reprocessed, so they have no type, facts or chunks. | A reprocess command | 1.17 |
| 22 | Medium | With a missing or bad model key, the owner only sees "Processing failed unexpectedly" after 3 attempts. | Fail at startup, or a clearer message | 1.17 |
| 23 | Medium | Model rate limits use up a job's 3 attempts. | Wait and retry without counting | 1.17 |
| 24 | Low | A crash between saving a file and writing its row leaves an unused file on disk. | Cleanup command | 6.6 |
| 25 | Low | The retry delay (30 s times the attempt number) was added without being in the PRD. | Confirm and record it | Any time |

## Services and privacy
| # | Priority | Concern | Possible fix | When |
|---|---|---|---|---|
| 26 | Medium | The default model is now a paid one, but pointing the settings back at a free model would send real documents to it, and nothing stops that. | Refuse free endpoints for real owners | 6.4 |
| 28 | Low | The OpenRouter key expires on 2027-01-18, and the reranker needs it. | New key | 4.1 |
| 29 | Low | LangSmith settings are in `.env`, but nothing passes them to LangChain (PRD C18). | Wire up tracing | 2.11 |

## Found by the evals (3.4)
| # | Priority | Concern | Possible fix | When |
|---|---|---|---|---|
| 98 | Low | Fixed (C33): pay figures are cut from document text. The cut reads English wording with a figure, so "I take home 12 a month" or a figure in words would slip through a question that isn't about pay. It can also cut a harmless line, such as money saved on salaries. | Add phrasings as they turn up; warn the owner at review | Milestone 4 |
| 99 | High | A fact read from a heading, such as a job title, has no section to open: all of the eval owner's jobs, and most projects and degrees. The visitor can't check the claim. | Open the first section under the heading | Before launch |
| 100 | Medium | A project named on its own ("What is MOTH?") is labelled unrelated and not searched. Also seen with the real owner's data. | Give the scope step the owner's project names | Milestone 4 |
| 101 | Low | The eval judge is the same model that writes answers, and may be lenient with its own mistakes. | Spot-check its reasons, or use another model | Milestone 4 |
| 102 | High | "How long was she at Lumen?" can give a wrong total (78 months for about 31). The duration tool takes a skill or a job title, not an employer, so "Software Engineer" also counts "Senior Software Engineer" elsewhere. | Let the tool take an employer | Before launch |
| 103 | Medium | Removing private details (5.1) rests on English patterns and one model reading. Wording both miss is stored, and a harmless sentence the model marks is lost until the owner types it back. The record says where, not what. | Watch real documents; add patterns | Milestone 6 |
| 104 | Medium | "How can I email her?" sometimes says the address is in her resume without giving it: the writer cited the passage, not the profile field that code writes out. | Prefer the profile field for contact details | Milestone 4 |
