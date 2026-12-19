# FindKin source reference

This directory documents how the original FindKin application is built.

| Area | What is included |
| --- | --- |
| Backend | Report and case workflows, photos and evidence, review, retention, notifications, model adapter, and scoring source |
| Frontend | Report forms and views, gallery, evidence and photo controls, coordination, notifications, and shared styling |
| Runnable public interface | [FindKin homepage and gallery](../showcase/README.md) |

The reference source retains role checks and interfaces to the private application. Some imports refer to those omitted modules. The reference is for reviewing the implementation and cannot be deployed on its own. The runnable showcase has no sign-in, account creation, admin entry points, case intake or live inference.

Authentication routes, enrollment, OTP generation and delivery, credential tooling, production infrastructure, records, photos, research data, and model weights are outside this repository. Model source describes the adapter and scorer. It does not include the trained checkpoint.
