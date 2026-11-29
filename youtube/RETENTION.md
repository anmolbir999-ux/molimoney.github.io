# How the bot keeps people watching

Each finding below is matched to where the bot uses it. The prompt rules live in `story.py` (`RETENTION_RULES`), and the visual side lives in `comic.py`.

## What the research says

| Finding | What it means for a Short |
|---|---|
| **Curiosity is an "information gap."** People feel a pull to close the gap between what they know and what they want to know (Loewenstein, 1994). | Open one specific question in the first line, and don't answer it until the end. |
| **The brain treats information like a reward.** Midbrain dopamine neurons respond to getting information much as they do to food or money. Learning tracks an "information prediction error": the gap between what you expected to learn and what you got (Marvin & Shohamy). | A twist that changes what the viewer thought they knew is the payoff that keeps them watching. |
| **Dopamine fires on surprise, not on expected rewards.** It tracks expectations being broken, and how big the gap is (Diederen & Fletcher, 2020). | Keep setting up expectations, then break them every few scenes. |
| **Waiting for a reward is enjoyable in itself.** Prediction errors also make anticipation more enjoyable (Iigaya et al., *Science Advances*, 2020). | Promise the payoff early, then delay it with countdowns and deadlines. |
| **Curious people remember more,** including unrelated things they saw while curious. Curiosity activated reward areas (nucleus accumbens, SN/VTA) that interacted with the hippocampus (Gruber, Gelman & Ranganath, *Neuron*, 2014). A later study did not find the same reward-network effect, so treat the brain-circuit detail as debated. | Curious viewers remember the channel. |
| **Unfinished things stick in the mind** (the Zeigarnik effect). | Open a new question before closing the previous one. |
| **The brain re-focuses whenever something new appears** (the orienting response). | Change something on screen every 2–3 seconds. |
| **People judge an experience by its peak and its ending** (Kahneman's peak-end rule). | Put the strongest moment near the end, and loop the last line back to the first. |
| **The first seconds decide whether people swipe.** Most published numbers on this come from creator blogs, not controlled studies, so treat specific percentages as rough guides. | A hook on screen and in the voice at once. Captions are always on, because many people watch with the sound off. |

## Where each finding is used in the bot

**Story** (`story.py`):
1. **Pick the best premise.** Claude pitches 6 premises and scores each one for curiosity, surprise, stakes and novelty. The code picks the best one, weighting curiosity and surprise the most.
2. **Write to the playbook.** Each scene is tagged with its job (`beat`): hook, context, escalation, twist, false relief, cliffhanger, reveal or loop-back. The playbook also requires:
   - an extreme first line that opens the main question
   - a broken expectation every 3–4 scenes
   - "but/therefore" links between scenes, never "and then"
   - rising stakes, with specific numbers
   - a mini-cliffhanger about every 8 seconds
   - an ending that loops back to the start
   - characters arguing and reacting in their own voices
3. **Edit for retention.** A second Claude pass audits the draft line by line for places a viewer would get bored and swipe away, then rewrites it, cutting words rather than adding them.

**Visuals and sound** (`comic.py`, `render.py`):
- **The hook is shown and spoken at the same time.** Big hook text appears for 2.5 seconds while the first line is spoken.
- **A new shot about every 2 seconds.** Each scene's panel slams in, and partway through, a close-up panel of the speaker pops in.
- **Big moments get extra emphasis:** speed lines, a camera shake, and an onomatopoeia starburst with an impact sound.
- **Captions highlight each word as it's spoken,** for people watching with the sound off.
- **A progress bar** shows that the end is close, which makes finishing feel rewarding.
- **Every video uses a different template,** so the channel doesn't feel repetitive.

## Sources
- [Marvin & Shohamy: curiosity and information prediction errors](https://shohamylab.zuckermaninstitute.columbia.edu/sites/default/files/2017-02/Curiosity.pdf)
- [Gruber, Gelman & Ranganath (2014): states of curiosity modulate learning via the dopaminergic circuit](https://pmc.ncbi.nlm.nih.gov/articles/PMC4252494)
- [Gruber & Ranganath: the PACE framework for curiosity](https://pmc.ncbi.nlm.nih.gov/articles/PMC6891259)
- [Iigaya et al. (2020): anticipation and reward prediction errors](https://pmc.ncbi.nlm.nih.gov/articles/PMC7304967)
- [Filimon et al. (2020): information expectation vs reward in the striatum](https://pmc.ncbi.nlm.nih.gov/articles/PMC7334472)
- [Diederen & Fletcher (2020): dopamine and prediction errors, a review](https://pmc.ncbi.nlm.nih.gov/articles/PMC7804370)
- [Information as reward in dopamine neurons](https://pmc.ncbi.nlm.nih.gov/articles/7928425)
- [Follow-up study questioning the reward-network finding](https://centaur.reading.ac.uk/116034/1/imag_a_00134.pdf)
- [Practitioner notes on first-3-second hooks (anecdotal)](https://www.opus.pro/blog/youtube-shorts-hook-formulas)
