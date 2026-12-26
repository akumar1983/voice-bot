# Shakti Pumps feedback voice bot

The bot calls a customer after a complaint is closed, asks the feedback questions from the flow chart, and saves the answers, transcript and summary. It opens in Hindi, then replies in Hindi, English or Marathi to match the customer.

LiveKit carries the call, on LiveKit Cloud or on your own server. Sarvam AI does the listening, the understanding and the voice. The order of questions is fixed in code, so the language model cannot skip or invent a question.

## Start the web tester

You need Python 3.10 or newer, a LiveKit Cloud project and a Sarvam API key.

1. In this folder, run:

   ```
   python -m venv .venv
   source .venv/bin/activate        (Windows: .venv\Scripts\activate)
   pip install -r requirements.txt
   ```

2. Copy `.env.example` to `.env`. Fill in the three `LIVEKIT_` values and `SARVAM_API_KEY`.
3. In one terminal, start the bot: `python agent.py dev`
4. In a second terminal, start the tester: `python server.py`
5. Open http://localhost:8000, press **Start web call** and allow the microphone.

Browsers allow the microphone only on `localhost` or an `https` address. To let other people test, set `TESTER_PASSWORD`, run the tester with `HOST=0.0.0.0`, and put it behind https. They sign in as `tester`.

## Run everything on your own Ubuntu server

`setup.sh` installs LiveKit, its phone service, the bot, the web tester and https. LiveKit Cloud is not needed.

1. Point a domain at the server's public IP address.
2. In your hosting provider's firewall, open TCP 80, 443, 5060 and 7881, and UDP 5060, 10000-20000 and 50000-60000.
3. In this folder on the server, run `sudo bash setup.sh`.

Run it again to add a phone line, after a change to the code, or if the server's IP address changes. Your answers are kept in `.env`. Calls are kept in a Docker volume. To copy them out, run `sudo docker compose cp web:/app/data/calls ./calls-backup`.

## Turn on phone calls

Get a number and a SIP trunk from a provider that serves India, such as [Plivo](https://docs.livekit.io/telephony/start/providers/plivo/). Ask the provider which rules apply to automated calls. Calls to Indian numbers must stay inside India, so the server must be in India.

- **Own server:** run `sudo bash setup.sh` again and enter the trunk's details.
- **LiveKit Cloud:** create an [outbound trunk](https://docs.livekit.io/telephony/making-calls/outbound-trunk/) with `"destination_country": "in"`, then put its id in `.env` as `SIP_OUTBOUND_TRUNK_ID`.

Another system can start a call with `POST /api/phone-call`, sending `customer_name`, `complaint_number`, `service_person` (`engineer` or `freelancer`) and `phone_number`.

## Where results go

Each call is saved in `data/calls/` as a JSON file. These files hold customer names and phone numbers, so keep the folder private.

- **Salesforce:** set `CRM_TARGET=salesforce` and the `SALESFORCE_` values from an app that uses the client credentials flow. Create a custom object `Call_Feedback__c` with the fields listed in `salesforce_fields` in `shakti/results.py`. `Call_Id__c` must be a unique external ID.
- **SAP or anything else:** set `CRM_TARGET=webhook` and `CRM_WEBHOOK_URL`. The full call is posted there as JSON.

If the send fails, the call stays saved. Run `python -m shakti.results retry` to send it again. On a server, use `sudo docker compose exec bot python -m shakti.results retry`.

## Change the bot

| To change | Edit |
| --- | --- |
| What the bot says, in any language | `shakti/script.py` |
| The order of questions and branches | `shakti/flow.py` |
| How replies are understood | `shakti/nlu.py` |
| Voice | `SARVAM_VOICE` in `.env` |

Run the tests with `pip install -r requirements-dev.txt` and `python -m pytest`. They need no keys.

## Cases the flow chart does not cover

- A reply the bot cannot understand is asked again twice, then recorded as `unclear`.
- A silent customer is prompted twice, then the call ends.
- A customer who is busy partway through is asked for a call back time. The bot saves the time but does not place that call by itself.
- A wrong number, or a request to stop, ends the call politely.
- A question the bot cannot answer is pointed to customer care.
- A referral number must be a valid ten digit Indian mobile number.
