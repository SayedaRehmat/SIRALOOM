# Owner handbook: run SIRALOOM without help from Claude

For the owner of SIRALOOM. Keep a printed copy. Nothing here needs programming.

## Keep safe (two copies, in two places)

| What | Why |
|---|---|
| `siraloom-secret.key` | Makes licenses. Lost: no renewals for packages already sold. Stolen: others can make licenses |
| `license-maker.html` | The page that makes licenses, invoices and cancellations. It works without the internet |
| Every `license.json` you send | Needed to check a removal code or to cancel |
| The newest package `siraloom-VERSION.tar.gz` with its `.sha256` file | You can still deliver when GitHub is not reachable |
| A copy of the repository (GitHub, green button **Code**, **Download ZIP**) | The source text |

GitHub, the website (Vercel) and the packages go on without a Claude subscription.

## A new laboratory

1. Send the package, `INSTALLATION_GUIDE.md` and the license agreement.
2. They install it and send you the **Installation ID** and the **Machine code** (shown in SIRALOOM under Settings, About this installation). The machine code has three parts, for example `1A2B3C4D5E6F-A1B2C3D4E5F6-9F8E7D6C5B4A`; on Kubernetes the middle part is `0`.
3. Open `license-maker.html`, Part 2. Choose the plan, paste both numbers, choose your secret key file, press **Make the license file**.
4. Send them `license.json`. They install it on the same page of SIRALOOM.
5. Write down: laboratory, license number, end date, price, date of payment.

## Later

| Question | Answer |
|---|---|
| Renewal | After the payment make a new license file, the same way. They install it; nothing else changes |
| More accounts or analyses | The same: a new file with higher numbers |
| They have a new server | They send the new machine code. New analyses go on for 14 days, so there is time |
| They do not pay | Send no new file. At the end date no new analysis starts. Their cases and reports stay open |
| Stop a license early | Part 5 of the license maker (only for a license with the online check) |
| They end it themselves | They run `sudo ./siraloomctl license remove` and send the removal code; check it in Part 4 |

## When a laboratory reports a problem

1. Ask for: the version (Settings, About this installation), the exact message, a picture, what they pressed, and the output of
   `sudo ./siraloomctl doctor`. **Never** ask for patient names or files.
2. First help, on their server: `sudo ./siraloomctl status`, then `sudo ./siraloomctl restart`. Running analyses go on by themselves.
3. Before every upgrade: `sudo ./siraloomctl backup`.
4. If a result looks wrong: they do not sign it, they keep their present method, and you write the problem down.
   A wrong result is more serious than a program that stops.
5. Any software developer can continue the work: the repository has the source text, about 6,700 automatic tests, and
   `docs/validation/FAILURE_MODES.md`, the list of every fault found and how it was repaired.

## Say the truth to laboratories

- Tested with public genomes and exomes and with published patients. **Not** certified, approved or validated by a laboratory.
- Each laboratory must validate it itself before it uses it for patients. The pilot is for that.
- Small variants only: no copy number changes, structural variants, repeat expansions, mitochondrial or tumor variants.
