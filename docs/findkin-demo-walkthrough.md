# FindKin instructor walkthrough

Start the [localhost app](findkin-web.md) before the presentation. Check that
the header reports **Local model ready** and that the dashboard metrics load.

| Time | Action and explanation |
| --- | --- |
| 0:00–0:35 | Open **Dashboard**. Introduce FindKin as an AI341 research prototype for ranking candidates for human review. Show the fresh final cohort’s 25% Rank-1 and 53% Rank-5 before rejection, then point out that only 3 of 100 enrolled queries were accepted correctly and 9 of 150 unknown queries passed the gate. |
| 0:35–1:35 | In **Identity Search**, select **FK-022** and run retrieval. Its leading candidate passed the 0.8195 gate in the local check. Explain that the CNN encodes an aligned crop as a unit 128-D vector and cosine is a dot product with a gallery embedding. Select **FK-003** and rerun. The leading identity is correct in this example but its score falls below the cutoff. |
| 1:35–2:15 | Click the arrow beside a candidate for **Explainable AI**. Point to the prepared input, heatmap and overlay. Explain that Grad-CAM uses gradients of one cosine score with respect to the query’s last convolutional map. The color shows local attribution for that score. |
| 2:15–2:55 | Open **Robustness Lab**, choose **FK-022**, reduce brightness and add center occlusion. Apply the changes and compare the two rankings and gate decisions. Each run uses one development example and the same frozen gallery. |
| 2:55–4:00 | In **Model Analytics**, show the original-validation comparison (13.75% CE to 42.5% for the selected triplet recipe), then **Calibration** and **Robustness and efficiency**. Describe training changes as a recipe comparison. The saved paired test fell from 23.75% to 12.5% Rank-1 under the fixed shift, and the tuned model rejected all 80 shifted probes. |
| 4:00–4:30 | Use **Model Information** to summarize the three convolution blocks, the spatial pooling grid and the cross-entropy plus triplet objective. Close with the need for independent verification and the limits of aligned LFW portraits. |

If the demo build is unavailable, run the Gradio command in the
[local setup guide](findkin-web.md). Use the saved IEEE report and analysis
notebook to show test evidence if the runtime cannot start.
