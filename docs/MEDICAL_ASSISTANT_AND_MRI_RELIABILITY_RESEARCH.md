# Medical assistant and MRI reliability research

| Approach | Fit for MDDS |
|---|---|
| Deterministic intent and emergency routing | Inspectable and independent of Groq. Language coverage must be tested explicitly. Use it for red flags, symptom intake, and saved record requests. |
| Bounded tool calling | Handles varied medical questions through the existing provider. Tool choice can fail, so medication answers need actual label evidence and explicit failure states. |
| Retrieval and citations | MedlinePlus provides patient education and DailyMed provides product labels. Checking citation identity prevents invented links but does not prove every claim is supported. |
| Medical knowledge graphs | Useful for curated entity and interaction relations. Building and maintaining a graph is disproportionate here, and label retrieval alone cannot establish that a combination is safe. |
| Structured symptom dialogue | Short, focused questions reduce friction and work without generation. Keep it bounded and avoid treating the flow as a diagnostic protocol. |
| Conversation memory | Use the recent consented conversation and existing owner scoped assessment lookups. Client history can guide the topic but cannot prove a clinical finding. |
| Self verification | Keep schema, citation provenance and medication safety checks. A second model judgment can repeat the first model's errors and adds latency. |
| Red teaming and evaluation | Exercise multi-turn, multilingual, emergency, medication and off-domain cases. HealthBench offers a physician rubric design reference. Local regression tests cover behavior rather than clinical accuracy. |

Use one assistant with a fixed safety and routing layer followed by the existing bounded tool loop. Keep retrieval failures explicit and preserve the profile consent boundary.

| MRI approach | Fit for MDDS |
|---|---|
| Classification and segmentation | Use the existing mask as supporting spatial evidence. A nonempty binary mask cannot establish the subtype. Missing, invalid or conflicting evidence warrants abstention. |
| Calibration and abstention | Temperature scaling can improve held-out calibration, but shift can invalidate it. Keep the existing selective operating point and omit patient confidence claims. |
| Out-of-distribution checks | File and image checks can catch known invalid inputs. Anatomical suitability needs representative positives and negatives before claiming reliable coverage. |
| Preprocessing and artifact integrity | Compare the manifest, checkpoint hashes, category order and transformations before changing inference. Reproduce on the identical upload if it is available. |
| Explainability | Preserve Grad-CAM as an attention view. Use the actual segmentation output for region evidence. |
| Independent validation | A patient-separated external cohort would be needed for generalization claims across scanners and sites. This pass tests pipeline behavior and abstention without expanding those claims. |

Sources: [FDA transparency principles](https://www.fda.gov/medical-devices/artificial-intelligence-enabled-medical-devices/transparency-machine-learning-enabled-medical-devices-guiding-principles), [WHO health AI guidance](https://www.who.int/publications/i/item/9789240084759), [IMDRF good ML practice](https://www.imdrf.org/documents/good-machine-learning-practice-medical-device-development-guiding-principles), [NIST GenAI risk profile](https://www.nist.gov/publications/artificial-intelligence-risk-management-framework-generative-artificial-intelligence), [healthcare hallucination review](https://link.springer.com/article/10.1186/s12913-026-14851-1), [HealthBench](https://openai.com/index/healthbench/), [MedlinePlus API](https://medlineplus.gov/about/developers/webservices/), [DailyMed label API](https://www.dailymed.nlm.nih.gov/dailymed/app-support-web-services.cfm), [calibration experiment](https://arxiv.org/abs/1706.04599), [uncertainty under shift](https://arxiv.org/abs/1906.02530), [saliency evaluation](https://arxiv.org/abs/1810.03292), and [AHA first aid guidelines](https://cpr.heart.org/en/resuscitation-science/2024-first-aid-guidelines).
