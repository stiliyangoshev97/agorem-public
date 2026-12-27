/** @fileoverview Operator Site controls: the announcement bar + maintenance toggles, the footer social
 * links, and the emergency LLM controls (the daily spend ceiling + the kill-switch). Each saves to
 * app_settings and is live across the site within ~a minute (the operator's own view updates at once). A
 * blocking maintenance mode never locks the operator out: he is exempt and /admin + sign-in stay open. */
import { useEffect, useState } from 'react';
import { Button, Card, Checkbox, Input, Spinner, Text, Textarea } from '@/shared/components/ui';
import { useSiteSettings, useUpdateSiteSettings } from '../hooks/useAdmin';
import { messageText } from '../schemas/admin';

const BUDGET_MIN_CENTS = 100;
const BUDGET_MAX_CENTS = 1_000_000;

export function SiteControls() {
  const settings = useSiteSettings();
  const update = useUpdateSiteSettings();

  const [announcementActive, setAnnouncementActive] = useState(false);
  const [announcementEn, setAnnouncementEn] = useState('');
  const [maintenanceActive, setMaintenanceActive] = useState(false);
  const [maintenanceEn, setMaintenanceEn] = useState('');
  const [emailFeedback, setEmailFeedback] = useState(true);
  const [emailProblem, setEmailProblem] = useState(true);
  const [facebook, setFacebook] = useState('');
  const [x, setX] = useState('');
  const [linkedin, setLinkedin] = useState('');
  const [budgetEuros, setBudgetEuros] = useState('');
  const [killSwitch, setKillSwitch] = useState(false);

  useEffect(() => {
    const d = settings.data;
    if (!d) return;
    setAnnouncementActive(d.announcement.active);
    setAnnouncementEn(messageText(d.announcement.message));
    setMaintenanceActive(d.maintenance.active);
    setMaintenanceEn(messageText(d.maintenance.message));
    setEmailFeedback(d.feedback_email_notify.feedback);
    setEmailProblem(d.feedback_email_notify.problem);
    setFacebook(d.social.facebook ?? '');
    setX(d.social.x ?? '');
    setLinkedin(d.social.linkedin ?? '');
    setBudgetEuros((d.llm.daily_budget_cents / 100).toString());
    setKillSwitch(d.llm.kill_switch);
  }, [settings.data]);

  if (settings.isPending) {
    return (
      <Card padding="lg">
        <Spinner />
      </Card>
    );
  }
  if (settings.isError) {
    return (
      <Card padding="lg">
        <Text variant="muted">Could not load the site controls.</Text>
      </Card>
    );
  }

  const handleSaveSite = () => {
    update.mutate({
      announcement_active: announcementActive,
      announcement_message: { en: announcementEn },
      maintenance_active: maintenanceActive,
      maintenance_message: { en: maintenanceEn },
      feedback_email_notify: { feedback: emailFeedback, problem: emailProblem },
    });
  };

  const handleSaveSocial = () => {
    update.mutate({
      social: {
        facebook: facebook.trim() || null,
        x: x.trim() || null,
        linkedin: linkedin.trim() || null,
      },
    });
  };

  const budgetCents = Math.round(parseFloat(budgetEuros) * 100);
  const budgetValid =
    Number.isFinite(budgetCents) && budgetCents >= BUDGET_MIN_CENTS && budgetCents <= BUDGET_MAX_CENTS;

  const handleSaveEmergency = () => {
    if (!budgetValid) return;
    update.mutate({ llm: { daily_budget_cents: budgetCents, kill_switch: killSwitch } });
  };

  return (
    <div className="space-y-6">
      <Card padding="lg">
        <Text className="font-medium">Site announcement and maintenance</Text>
        <Text variant="muted" size="sm" className="mt-0.5">
          Both are live across the site within about a minute. Maintenance blocks everyone but you, and
          stops runs and payments; you stay exempt and can always sign in and reach this page to turn it off.
        </Text>

        <div className="mt-5 space-y-6">
          <div className="space-y-3">
            <Checkbox
              checked={announcementActive}
              onChange={setAnnouncementActive}
              label="Show the announcement bar"
            />
            <div className="max-w-xl">
              <Textarea
                id="announcement-en"
                label="Announcement"
                rows={2}
                maxLength={500}
                value={announcementEn}
                onChange={(e) => setAnnouncementEn(e.target.value)}
              />
            </div>
          </div>

          <div className="space-y-3 border-t border-ink/10 pt-5">
            <Checkbox
              checked={maintenanceActive}
              onChange={setMaintenanceActive}
              label="Put the app under maintenance (blocks everyone but you)"
            />
            <div className="max-w-xl">
              <Textarea
                id="maintenance-en"
                label="Maintenance message"
                rows={2}
                maxLength={500}
                value={maintenanceEn}
                onChange={(e) => setMaintenanceEn(e.target.value)}
              />
            </div>
          </div>

          <div className="space-y-3 border-t border-ink/10 pt-5">
            <Text className="font-medium">Feedback and problem reports</Text>
            <Text variant="muted" size="sm" className="mt-0.5">
              Clients leave feedback or report a problem from each product page. Turn the email
              notifications off per kind here; everything still lands in the Feedback inbox.
            </Text>
            <Checkbox
              checked={emailFeedback}
              onChange={setEmailFeedback}
              label="Email me when a client leaves feedback"
            />
            <Checkbox
              checked={emailProblem}
              onChange={setEmailProblem}
              label="Email me when a client reports a problem"
            />
          </div>

          <Button variant="secondary" onClick={handleSaveSite} disabled={update.isPending} className="w-fit">
            {update.isPending ? 'Saving…' : 'Save site settings'}
          </Button>
        </div>
      </Card>

      <Card padding="lg">
        <Text className="font-medium">Footer social links</Text>
        <Text variant="muted" size="sm" className="mt-0.5">
          The links shown in the footer. Paste a full web address (starting with https). Leave one empty to
          hide it. Changes are live within about a minute, with no redeploy.
        </Text>

        <div className="mt-5 max-w-xl space-y-4">
          <Input
            id="social-facebook"
            label="Facebook"
            type="url"
            maxLength={300}
            inputMode="url"
            placeholder="https://facebook.com/youragorem"
            value={facebook}
            onChange={(e) => setFacebook(e.target.value)}
          />
          <Input
            id="social-x"
            label="X"
            type="url"
            maxLength={300}
            inputMode="url"
            placeholder="https://x.com/youragorem"
            value={x}
            onChange={(e) => setX(e.target.value)}
          />
          <Input
            id="social-linkedin"
            label="LinkedIn"
            type="url"
            maxLength={300}
            inputMode="url"
            placeholder="https://linkedin.com/company/youragorem"
            value={linkedin}
            onChange={(e) => setLinkedin(e.target.value)}
          />
          <Button
            variant="secondary"
            onClick={handleSaveSocial}
            disabled={update.isPending}
            className="w-fit"
          >
            {update.isPending ? 'Saving…' : 'Save social links'}
          </Button>
        </div>
      </Card>

      <Card padding="lg">
        <Text className="font-medium">Emergency AI controls</Text>
        <Text variant="muted" size="sm" className="mt-0.5">
          Two safety valves for AI spend. They take effect within seconds, with no redeploy. Use these if
          spend spikes or you see abuse.
        </Text>

        <div className="mt-5 space-y-6">
          <div className="max-w-xs space-y-1.5">
            <Input
              id="llm-budget"
              label="Daily AI spend ceiling (euros)"
              type="number"
              min={BUDGET_MIN_CENTS / 100}
              max={BUDGET_MAX_CENTS / 100}
              step="0.01"
              value={budgetEuros}
              onChange={(e) => setBudgetEuros(e.target.value)}
            />
            <Text variant="muted" size="sm">
              Above this, the site stops making new AI calls for the rest of the day and shows a calm
              capacity message. Between 1 and 10,000 euros.
            </Text>
          </div>

          <div className="space-y-2 border-t border-ink/10 pt-5">
            <Checkbox
              checked={killSwitch}
              onChange={setKillSwitch}
              label="Stop all AI calls now (kill switch)"
            />
            <Text variant="muted" size="sm">
              While this is on, no product that uses AI will run, on any path. Turn it off to resume. The
              rest of the site keeps working.
            </Text>
          </div>

          <Button
            variant="secondary"
            onClick={handleSaveEmergency}
            disabled={update.isPending || !budgetValid}
            className="w-fit"
          >
            {update.isPending ? 'Saving…' : 'Save emergency controls'}
          </Button>
        </div>
      </Card>
    </div>
  );
}
