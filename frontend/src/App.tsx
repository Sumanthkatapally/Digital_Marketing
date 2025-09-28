import { useCallback, useMemo, useState } from 'react';
import {
  Accordion,
  AccordionDetails,
  AccordionSummary,
  Box,
  Button,
  Chip,
  CircularProgress,
  Container,
  CssBaseline,
  Divider,
  Grid,
  List,
  ListItem,
  ListItemIcon,
  ListItemText,
  MenuItem,
  Paper,
  Stack,
  TextField,
  Typography,
} from '@mui/material';
import AutoAwesomeIcon from '@mui/icons-material/AutoAwesome';
import BarChartIcon from '@mui/icons-material/BarChart';
import CheckCircleOutlineIcon from '@mui/icons-material/CheckCircleOutline';
import ExpandMoreIcon from '@mui/icons-material/ExpandMore';
import InsightsIcon from '@mui/icons-material/Insights';
import QueryStatsIcon from '@mui/icons-material/QueryStats';
import TimelineIcon from '@mui/icons-material/Timeline';

import SectionHeader from './components/SectionHeader';

interface RedditAbout {
  title?: string;
  subscribers?: number;
  active_user_count?: number;
  description?: string;
}

interface ActivitySnapshot {
  hourly_counts: number[];
  weekday_counts: number[];
}

interface RedditInsights {
  about: RedditAbout;
  activity: ActivitySnapshot;
  peak_hours_utc: number[];
  keywords: [string, number][] | { keyword: string; frequency: number }[];
  flairs: [string, number][] | { flair: string; count: number }[];
  engagement: Record<string, number>;
}

interface Variant {
  title: string;
  body: string;
  cta?: string;
}

interface CampaignPlan {
  campaign_overview: string;
  audience_signals: string;
  timing_strategy: string;
  content_variants: Variant[];
  next_steps: string[];
  reddit_insights?: RedditInsights;
  mastodon_context?: Record<string, unknown> | null;
}

const DEFAULT_TONES = ['informal', 'insightful', 'story-driven'];

const formatNumber = (value?: number): string => {
  if (value === null || value === undefined) return '--';
  return value.toLocaleString();
};

const App = () => {
  const [subreddit, setSubreddit] = useState('marketing');
  const [idea, setIdea] = useState(
    'Launching a new breathable trail-running shoe; want feedback from everyday runners.'
  );
  const [tones, setTones] = useState<string[]>(DEFAULT_TONES);
  const [variantCount, setVariantCount] = useState(3);
  const [insights, setInsights] = useState<RedditInsights | null>(null);
  const [campaignPlan, setCampaignPlan] = useState<CampaignPlan | null>(null);
  const [variants, setVariants] = useState<Variant[]>([]);
  const [loadingInsights, setLoadingInsights] = useState(false);
  const [loadingPlan, setLoadingPlan] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const fetchInsights = useCallback(async () => {
    if (!subreddit) return;
    setLoadingInsights(true);
    setError(null);
    try {
      const response = await fetch(`/api/subreddit/${subreddit}`);
      if (!response.ok) {
        const detail = await response.json().catch(() => ({ detail: response.statusText }));
        throw new Error(detail.detail || 'Unable to fetch subreddit data');
      }
      const payload = (await response.json()) as RedditInsights;
      setInsights(payload);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Unknown error');
    } finally {
      setLoadingInsights(false);
    }
  }, [subreddit]);

  const generateCampaignPlan = useCallback(async () => {
    if (!subreddit || !idea) {
      setError('Provide both the subreddit and campaign idea.');
      return;
    }
    setLoadingPlan(true);
    setError(null);
    setCampaignPlan(null);
    setVariants([]);
    try {
      const response = await fetch('/api/campaign-plan', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ idea, subreddit, tones, variant_count: variantCount }),
      });
      if (!response.ok) {
        const detail = await response.json().catch(() => ({ detail: response.statusText }));
        throw new Error(detail.detail || 'Unable to generate campaign plan');
      }
      const payload = (await response.json()) as CampaignPlan;
      setCampaignPlan(payload);
      setVariants(payload.content_variants ?? []);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Unknown error');
    } finally {
      setLoadingPlan(false);
    }
  }, [idea, subreddit, tones, variantCount]);

  const engagementCards = useMemo(() => {
    if (!insights) return null;
    const metricIcons: Record<string, JSX.Element> = {
      avg_score: <BarChartIcon color="primary" />,
      avg_comments: <InsightsIcon color="primary" />,
      score_std: <TimelineIcon color="primary" />,
      comment_std: <QueryStatsIcon color="primary" />,
      engagement_index: <AutoAwesomeIcon color="primary" />,
    };
    return (
      <Paper elevation={1} sx={{ p: 3, borderRadius: 3, bgcolor: 'background.paper' }}>
        <SectionHeader title="Engagement Benchmarks" subtitle="A quick snapshot of typical performance in the subreddit." />
        <Grid container spacing={2}>
          {Object.entries(insights.engagement).map(([metric, value]) => (
            <Grid item xs={12} sm={6} md={4} lg={3} key={metric}>
              <Paper
                elevation={0}
                sx={{
                  p: 2.5,
                  borderRadius: 2,
                  bgcolor: 'rgba(30, 136, 229, 0.08)',
                  border: '1px solid',
                  borderColor: 'rgba(30, 136, 229, 0.25)',
                  display: 'flex',
                  flexDirection: 'column',
                  gap: 1,
                }}
              >
                <Stack direction="row" alignItems="center" spacing={1}>
                  {metricIcons[metric]}
                  <Typography variant="overline" color="text.secondary">
                    {metric.replace(/_/g, ' ')}
                  </Typography>
                </Stack>
                <Typography variant="h5" fontWeight={600}>
                  {value}
                </Typography>
              </Paper>
            </Grid>
          ))}
        </Grid>
      </Paper>
    );
  }, [insights]);

  return (
    <>
      <CssBaseline />
      <Box
        sx={{
          minHeight: '100vh',
          bgcolor: '#f6f8fc',
          py: { xs: 4, md: 6 },
        }}
      >
        <Container maxWidth="lg" sx={{ pb: 10 }}>
          <Stack spacing={1} mb={3} alignItems="center">
            <Typography variant="h3" fontWeight={700} sx={{ color: '#2739d1', textAlign: 'center' }}>
              CampaignPulse
            </Typography>
            <Typography variant="subtitle1" color="text.secondary" sx={{ textAlign: 'center' }}>
              Turn subreddit insights into campaigns with viral clarity
            </Typography>
          </Stack>

          <Paper elevation={1} sx={{ p: { xs: 3, md: 4 }, borderRadius: 4, mb: 5 }}>
            <Stack spacing={3}>
              <Grid container spacing={3}>
                <Grid item xs={12} md={4}>
                  <TextField
                    label="Subreddit"
                    value={subreddit}
                    onChange={(e) => setSubreddit(e.target.value.replace(/^r\//, ''))}
                    helperText="Enter without the r/ prefix"
                    fullWidth
                  />
                </Grid>
                <Grid item xs={12} md={8}>
                  <Stack direction={{ xs: 'column', md: 'row' }} spacing={2} alignItems={{ md: 'center' }}>
                    <Button variant="contained" onClick={fetchInsights} disabled={loadingInsights} sx={{ minWidth: 180, height: 48 }}>
                      {loadingInsights ? <CircularProgress size={24} /> : 'Load Insights'}
                    </Button>
                    <Typography variant="body2" color="text.secondary">Pulls recent posts and community metadata</Typography>
                  </Stack>
                </Grid>
              </Grid>

              <Divider light />

              <Grid container spacing={3}>
                <Grid item xs={12} md={8}>
                  <TextField
                    label="Campaign Idea"
                    value={idea}
                    onChange={(e) => setIdea(e.target.value)}
                    multiline
                    minRows={4}
                    fullWidth
                    placeholder="Share the concept, the ask, and what success looks like for the community."
                  />
                </Grid>
                <Grid item xs={12} md={4}>
                  <Stack spacing={2}>
                    <TextField
                      label="Desired Tones"
                      value={tones.join(', ')}
                      onChange={(e) =>
                        setTones(
                          e.target.value
                            .split(',')
                            .map((t) => t.trim())
                            .filter(Boolean),
                        )
                      }
                      helperText="Comma separated"
                      placeholder="informal, insightful, story-driven"
                    />
                    <TextField
                      select
                      label="Variant Count"
                      value={variantCount}
                      onChange={(e) => setVariantCount(Number(e.target.value))}
                    >
                      {[1, 2, 3, 4, 5, 6].map((count) => (
                        <MenuItem key={count} value={count}>
                          {count}
                        </MenuItem>
                      ))}
                    </TextField>
                  </Stack>
                </Grid>
              </Grid>

              <Stack direction={{ xs: 'column', md: 'row' }} spacing={2}>
                <Button
                  variant="contained"
                  onClick={generateCampaignPlan}
                  disabled={loadingPlan}
                  sx={{ minWidth: 220, height: 48 }}
                >
                  {loadingPlan ? <CircularProgress size={24} /> : 'Generate Campaign Plan'}
                </Button>
                <Typography variant="body2" color="text.secondary">
                  AI blends insights + your idea into a plan with variants.
                </Typography>
              </Stack>
            </Stack>
          </Paper>

          {error && (
            <Paper variant="outlined" sx={{ p: 2.5, mb: 4, borderColor: 'error.light', bgcolor: '#fff5f5', borderRadius: 3 }}>
              <Typography color="error">{error}</Typography>
            </Paper>
          )}

          {insights && (
            <Stack spacing={3} mb={5}>
              <SectionHeader
                title="Community Intelligence"
                subtitle="High-level subreddit pulse combining audience size, tone, and engagement baselines."
              />
              <Grid container spacing={3}>
                <Grid item xs={12} md={4}>
                  <Paper
                    elevation={1}
                    sx={{
                      p: 3,
                      borderRadius: 3,
                      height: '100%',
                      display: 'flex',
                      flexDirection: 'column',
                      justifyContent: 'space-between',
                      gap: 2,
                    }}
                  >
                    <Stack spacing={1}>
                      <Typography variant="overline" color="text.secondary">
                        Subscribers
                      </Typography>
                      <Typography variant="h3" fontWeight={600}>
                        {formatNumber(insights.about.subscribers)}
                      </Typography>
                    </Stack>
                    <Paper
                      elevation={0}
                      sx={{
                        p: 2,
                        borderRadius: 2,
                        bgcolor: 'rgba(25,118,210,0.08)',
                      }}
                    >
                      <Typography variant="overline" color="text.secondary">
                        Active now
                      </Typography>
                      <Typography variant="h6">{formatNumber(insights.about.active_user_count)}</Typography>
                    </Paper>
                  </Paper>
                </Grid>
                <Grid item xs={12} md={8}>
                  <Paper elevation={1} sx={{ p: 3, borderRadius: 3, height: '100%' }}>
                    <Typography variant="overline" color="text.secondary">
                      Community voice
                    </Typography>
                    <Typography variant="body1" sx={{ whiteSpace: 'pre-line', mt: 1 }}>
                      {insights.about.description || 'No public description available.'}
                    </Typography>
                  </Paper>
                </Grid>
              </Grid>

              {engagementCards}
            </Stack>
          )}

          {campaignPlan && (
            <Stack spacing={3} mb={5}>
              <SectionHeader
                title="AI Campaign Blueprint"
                subtitle="Your idea, remixed with the subreddit’s culture and the latest Mastodon pulses."
              />

              <Paper
                elevation={2}
                sx={{
                  p: { xs: 3, md: 4 },
                  borderRadius: 4,
                  bgcolor: '#ffffff',
                  border: '1px solid',
                  borderColor: 'rgba(25,118,210,0.12)',
                }}
              >
                <Typography variant="overline" color="primary" gutterBottom>
                  Campaign Overview
                </Typography>
                <Typography variant="body1" sx={{ whiteSpace: 'pre-line' }}>{campaignPlan.campaign_overview}</Typography>
              </Paper>

              <Grid container spacing={3}>
                <Grid item xs={12} md={6}>
                  <Paper elevation={2} sx={{ p: { xs: 3, md: 4 }, borderRadius: 4 }}>
                    <Typography variant="overline" color="primary" gutterBottom>
                      Audience Signals
                    </Typography>
                    <Typography variant="body1" sx={{ whiteSpace: 'pre-line' }}>{campaignPlan.audience_signals}</Typography>
                  </Paper>
                </Grid>
                <Grid item xs={12} md={6}>
                  <Paper elevation={2} sx={{ p: { xs: 3, md: 4 }, borderRadius: 4 }}>
                    <Typography variant="overline" color="primary" gutterBottom>
                      Timing Strategy
                    </Typography>
                    <Typography variant="body1" sx={{ whiteSpace: 'pre-line' }}>{campaignPlan.timing_strategy}</Typography>
                  </Paper>
                </Grid>
              </Grid>

              <Paper elevation={2} sx={{ p: { xs: 3, md: 4 }, borderRadius: 4 }}>
                <Typography variant="overline" color="primary" gutterBottom>
                  Next Steps
                </Typography>
                <List>
                  {campaignPlan.next_steps.map((step, index) => (
                    <ListItem key={index} sx={{ alignItems: 'flex-start' }}>
                      <ListItemIcon sx={{ minWidth: 36, mt: '4px' }}>
                        <CheckCircleOutlineIcon color="primary" fontSize="small" />
                      </ListItemIcon>
                      <ListItemText primaryTypographyProps={{ variant: 'body2' }} primary={step} />
                    </ListItem>
                  ))}
                </List>
                {campaignPlan.reddit_insights && (
                  <Accordion disableGutters sx={{ border: '1px solid', borderColor: 'divider', borderRadius: 2 }}>
                    <AccordionSummary expandIcon={<ExpandMoreIcon />}>
                      <Typography variant="subtitle1">Reddit Data (Raw)</Typography>
                    </AccordionSummary>
                    <AccordionDetails>
                      <Box component="pre" sx={{ whiteSpace: 'pre-wrap', fontSize: 12, bgcolor: '#f8f8f8', p: 2, borderRadius: 1, overflow: 'auto' }}>
                        {JSON.stringify(campaignPlan.reddit_insights, null, 2)}
                      </Box>
                    </AccordionDetails>
                  </Accordion>
                )}
              </Paper>
            </Stack>
          )}

          {variants.length > 0 && (
            <Box mb={6}>
              <SectionHeader
                title="Content Variants"
                subtitle="Circulate these drafts for feedback, remix the tone, or schedule straight from here."
              />
              <Grid container spacing={3}>
                {variants.map((variant, index) => (
                  <Grid item xs={12} md={6} key={index}>
                    <Paper
                      elevation={2}
                      sx={{
                        p: 3,
                        borderRadius: 4,
                        height: '100%',
                        display: 'flex',
                        flexDirection: 'column',
                        gap: 2,
                        border: '1px solid',
                        borderColor: 'rgba(25,118,210,0.12)',
                      }}
                    >
                      <Typography variant="overline" color="text.secondary">
                        Variant {index + 1}
                      </Typography>
                      <Typography variant="h6" gutterBottom>
                        {variant.title}
                      </Typography>
                      <Typography variant="body2" color="text.secondary" sx={{ whiteSpace: 'pre-line', flexGrow: 1 }}>
                        {variant.body}
                      </Typography>
                      {variant.cta && (
                        <Chip label={`CTA: ${variant.cta}`} color="primary" variant="outlined" />
                      )}
                    </Paper>
                  </Grid>
                ))}
              </Grid>
            </Box>
          )}
        </Container>
      </Box>
    </>
  );
};

export default App;
