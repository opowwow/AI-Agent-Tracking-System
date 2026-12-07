import React, { useEffect, useState, useCallback } from 'react';

import { api, ApiClientError, getAuthToken, UNAUTHORIZED_EVENT } from './api/client';

import { SessionItem, TraceEvent, IntegrityResponse, AuthUser } from './types';

import { OverviewPage } from './components/OverviewPage';

import { SessionExplorer } from './components/SessionExplorer';

import { EventTimeline } from './components/EventTimeline';

import { IntegrityPanel } from './components/IntegrityPanel';

import { EventInspector } from './components/EventInspector';

import { ThemeToggle } from './components/ThemeToggle';

import { AuthGate } from './components/AuthGate';

import {

  Shield,

  Activity,

  Layers,

  FolderOpen,

  RefreshCw,

  Lock,

  LogOut,

  User,

} from 'lucide-react';

import { truncateUuid } from './utils/formatters';



export const App: React.FC = () => {

  const getInitialTab = (): 'overview' | 'explorer' | 'timeline' | 'integrity' => {

    const hash = typeof window !== 'undefined'

      ? window.location.hash.replace('#', '')

      : '';



    if (hash === 'explorer' || hash === 'timeline' || hash === 'integrity') {

      return hash;

    }



    return 'overview';

  };



  const [activeTab, setActiveTabState] = useState<

    'overview' | 'explorer' | 'timeline' | 'integrity'

  >(getInitialTab);



  const [authUser, setAuthUser] = useState<AuthUser | null>(null);

  const [checkingAuth, setCheckingAuth] = useState<boolean>(() => Boolean(getAuthToken()));



  const [sessions, setSessions] = useState<SessionItem[]>([]);

  const [selectedSession, setSelectedSession] = useState<SessionItem | null>(null);

  const [events, setEvents] = useState<TraceEvent[]>([]);

  const [selectedEventId, setSelectedEventId] = useState<string | null>(null);



  useEffect(() => {

    const token = getAuthToken();

    if (!token) {

      setCheckingAuth(false);

      return;

    }



    let cancelled = false;

    api

      .getCurrentUser()

      .then((user) => {

        if (!cancelled) {

          setAuthUser(user);

        }

      })

      .catch(() => {

        if (!cancelled) {

          setAuthUser(null);

        }

      })

      .finally(() => {

        if (!cancelled) {

          setCheckingAuth(false);

        }

      });



    return () => {

      cancelled = true;

    };

  }, []);



  useEffect(() => {

    const onUnauthorized = () => {

      setAuthUser(null);

      setSessions([]);

      setSelectedSession(null);

      setEvents([]);

      setQuickIntegrity(null);

    };



    window.addEventListener(UNAUTHORIZED_EVENT, onUnauthorized);

    return () => window.removeEventListener(UNAUTHORIZED_EVENT, onUnauthorized);

  }, []);



  const setActiveTab = (

    tab: 'overview' | 'explorer' | 'timeline' | 'integrity'

  ) => {

    setActiveTabState(tab);



    if (typeof window !== 'undefined') {

      window.location.hash = tab;

    }

  };



  useEffect(() => {

    const onHashChange = () => {

      const hash = window.location.hash.replace('#', '');



      if (

        hash === 'overview' ||

        hash === 'explorer' ||

        hash === 'timeline' ||

        hash === 'integrity'

      ) {

        setActiveTabState(hash);

      }

    };



    window.addEventListener('hashchange', onHashChange);



    return () => window.removeEventListener('hashchange', onHashChange);

  }, []);



  useEffect(() => {

    if (typeof window !== 'undefined') {

      const params = new URLSearchParams(window.location.search);

      const eventParam = params.get('event');



      if (eventParam) {

        setSelectedEventId(eventParam);

      }

    }

  }, []);



  const [loadingSessions, setLoadingSessions] = useState<boolean>(true);

  const [loadingEvents, setLoadingEvents] = useState<boolean>(false);

  const [sessionsError, setSessionsError] = useState<string | null>(null);

  const [eventsError, setEventsError] = useState<string | null>(null);

  const [backendOnline, setBackendOnline] = useState<boolean>(false);



  const [quickIntegrity, setQuickIntegrity] =

    useState<IntegrityResponse | null>(null);



  const dataAvailable = backendOnline && !sessionsError;



  // Load recorded sessions from the backend.

  const fetchSessions = useCallback(async () => {

    setLoadingSessions(true);

    setSessionsError(null);



    try {

      const data = await api.getSessions();



      setSessions(data);

      setBackendOnline(true);



      setSelectedSession((current) =>

        current

          ? data.find(

              (item) => item.session_id === current.session_id

            ) ?? null

          : data[0] ?? null

      );

    } catch (err) {

      setBackendOnline(false);



      if (err instanceof ApiClientError) {

        setSessionsError(`[${err.code}] ${err.message}`);

      } else {

        setSessionsError('Cannot connect to the recording system.');

      }

    } finally {

      setLoadingSessions(false);

    }

  }, []);



  // Load the events and integrity status for a selected session.

  const fetchEventsForSession = useCallback(async (sessionId: string) => {

    setLoadingEvents(true);

    setEventsError(null);



    try {

      const data = await api.getSessionEvents(sessionId);



      setEvents(data);



      try {

        const integ = await api.getSessionIntegrity(sessionId);



        setQuickIntegrity(integ);

      } catch {

        setQuickIntegrity(null);

      }

    } catch (err) {

      if (err instanceof ApiClientError) {

        setEventsError(`[${err.code}] ${err.message}`);

      } else {

        setEventsError('Failed to load events for this session.');

      }



      setEvents([]);

      setQuickIntegrity(null);

    } finally {

      setLoadingEvents(false);

    }

  }, []);



  useEffect(() => {

    if (authUser) {

      fetchSessions();

    }

  }, [authUser, fetchSessions]);



  useEffect(() => {

    if (authUser && selectedSession?.session_id) {

      fetchEventsForSession(selectedSession.session_id);

    } else {

      setEvents([]);

      setQuickIntegrity(null);

    }

  }, [authUser, selectedSession?.session_id, fetchEventsForSession]);



  const handleSelectSession = (session: SessionItem) => {

    setSelectedSession(session);

    setActiveTab('timeline');

  };



  const handleExploreFromOverview = (session: SessionItem) => {

    setSelectedSession(session);

    setActiveTab('timeline');

  };



  const handleGlobalRefresh = () => {

    fetchSessions();



    if (selectedSession?.session_id) {

      fetchEventsForSession(selectedSession.session_id);

    }

  };



  const handleLogout = async () => {

    await api.logout();

    setAuthUser(null);

    setSessions([]);

    setSelectedSession(null);

    setEvents([]);

    setQuickIntegrity(null);

  };



  if (checkingAuth) {

    return (

      <div className="min-h-screen flex items-center justify-center bg-cyber-950 text-slate-300 text-sm">

        Checking session...

      </div>

    );

  }



  if (!authUser) {

    return <AuthGate onAuthenticated={(user) => setAuthUser(user)} />;

  }



  return (

    <div className="min-h-screen flex flex-col bg-cyber-950 text-slate-100">



      {/* Header and project branding */}

      <header className="relative z-40 bg-cyber-900/90 backdrop-blur-md border-b border-cyber-700 px-4 sm:px-6 py-3">



        <div className="max-w-7xl mx-auto flex flex-col md:flex-row md:items-center justify-between gap-3">



          <div className="flex items-center space-x-3">



            <div className="w-9 h-9 rounded-xl bg-gradient-to-br from-cyan-500 to-indigo-600 flex items-center justify-center shadow-lg shadow-cyan-500/20">



              <Shield className="w-5 h-5 text-cyber-950" />



            </div>



            <div>



              <div className="flex items-center space-x-2">



                <span className="font-extrabold tracking-tight text-white text-xl">

                  AI Insight

                </span>



                <span className="text-[10px] font-mono px-1.5 py-0.5 rounded bg-cyan-950 text-cyan-400 border border-cyan-800">

                  FINAL PROTOTYPE

                </span>



              </div>



              <p className="text-[11px] text-slate-400 font-mono">

                Understand your AI

              </p>



            </div>



          </div>



          {/* AI interaction and system status */}

          <div className="flex flex-wrap items-center gap-3">



            <a

              href={`${api.getBaseUrl()}/demo`}

              className="px-4 py-2 rounded-lg bg-cyan-700 hover:bg-cyan-600 text-white font-semibold text-sm"

            >

              Run AI

            </a>



            {selectedSession && (



              <div className="flex items-center space-x-2 px-3 py-1.5 rounded-lg bg-cyber-850 border border-cyber-750 text-xs font-mono">



                <span className="text-slate-400 text-[10px] uppercase">

                  {dataAvailable

                    ? 'Selected:'

                    : 'Last selected (cached):'}

                </span>



                <span className="text-cyan-300 font-semibold">

                  {selectedSession.scenario_id}

                </span>



                <span className="text-slate-500 text-[11px]">

                  ({truncateUuid(selectedSession.session_id)})

                </span>



                {dataAvailable && quickIntegrity && (



                  <span

                    className={`ml-1 px-1.5 py-0.2 rounded text-[10px] font-bold ${

                      quickIntegrity.status === 'VALID'

                        ? 'bg-emerald-950 text-emerald-400 border border-emerald-800'

                        : 'bg-rose-950 text-rose-400 border border-rose-800'

                    }`}

                  >

                    {quickIntegrity.status}

                  </span>



                )}



              </div>



            )}



            <div className="flex items-center space-x-1.5 px-2.5 py-1.5 rounded-lg bg-cyber-850 border border-cyber-750 text-xs font-mono text-slate-400">



              <span

                className={`w-2 h-2 rounded-full ${

                  backendOnline

                    ? 'bg-emerald-400 animate-pulse'

                    : 'bg-rose-500'

                }`}

              />



              <span className="text-[11px]">

                {backendOnline ? 'Connected' : 'Disconnected'}

              </span>



            </div>



            <button

              type="button"

              onClick={handleGlobalRefresh}

              disabled={loadingSessions || loadingEvents}

              className="p-2 rounded-lg bg-cyber-800 hover:bg-cyber-700 text-slate-300 hover:text-white border border-cyber-700 transition-colors"

              title="Refresh all data"

              aria-label="Refresh all data"

            >



              <RefreshCw

                className={`w-4 h-4 ${

                  loadingSessions || loadingEvents

                    ? 'animate-spin text-cyan-400'

                    : ''

                }`}

              />



            </button>



            <div className="flex items-center space-x-1.5 px-2.5 py-1.5 rounded-lg bg-cyber-850 border border-cyber-750 text-xs font-mono text-slate-200">

              <User className="w-3.5 h-3.5 text-cyan-400" />

              <span className="text-[11px] font-semibold">

                {authUser.display_name || authUser.username}

              </span>

            </div>



            <button

              type="button"

              onClick={handleLogout}

              className="inline-flex items-center gap-1.5 px-2.5 py-1.5 rounded-lg bg-cyber-800 hover:bg-cyber-700 text-slate-300 hover:text-white border border-cyber-700 text-xs font-semibold transition-colors"

              title="Sign out"

            >

              <LogOut className="w-3.5 h-3.5" />

              <span>Sign Out</span>

            </button>



            <ThemeToggle />



          </div>



        </div>



        {/* Main navigation */}

        <div className="max-w-7xl mx-auto mt-3 pt-2 border-t border-cyber-800/80 flex items-center space-x-1 sm:space-x-2 text-xs font-mono overflow-x-auto">



          <button

            type="button"

            onClick={() => setActiveTab('overview')}

            className={`px-3 py-1.5 rounded-lg font-medium transition-colors flex items-center space-x-1.5 ${

              activeTab === 'overview'

                ? 'bg-cyber-700 text-white shadow border border-cyber-600'

                : 'text-slate-400 hover:text-slate-200 hover:bg-cyber-850'

            }`}

          >



            <Activity className="w-3.5 h-3.5 text-cyan-400" />



            <span>Overview</span>



          </button>



          <button

            type="button"

            onClick={() => setActiveTab('explorer')}

            className={`px-3 py-1.5 rounded-lg font-medium transition-colors flex items-center space-x-1.5 ${

              activeTab === 'explorer'

                ? 'bg-cyber-700 text-white shadow border border-cyber-600'

                : 'text-slate-400 hover:text-slate-200 hover:bg-cyber-850'

            }`}

          >



            <FolderOpen className="w-3.5 h-3.5 text-slate-400" />



            <span>AI Sessions</span>



            <span className="text-[10px] px-1.5 py-0.2 rounded bg-cyber-800 text-slate-300">

              {sessions.length}

            </span>



          </button>



          <button

            type="button"

            onClick={() => setActiveTab('timeline')}

            className={`px-3 py-1.5 rounded-lg font-medium transition-colors flex items-center space-x-1.5 ${

              activeTab === 'timeline'

                ? 'bg-cyber-700 text-white shadow border border-cyber-600'

                : 'text-slate-400 hover:text-slate-200 hover:bg-cyber-850'

            }`}

          >



            <Layers className="w-3.5 h-3.5 text-teal-400" />



            <span>Activity Timeline</span>



            {selectedSession && (



              <span className="text-[10px] px-1.5 py-0.2 rounded bg-cyber-800 text-cyan-300">

                {events.length}

              </span>



            )}



          </button>



          <button

            type="button"

            onClick={() => setActiveTab('integrity')}

            className={`px-3 py-1.5 rounded-lg font-medium transition-colors flex items-center space-x-1.5 ${

              activeTab === 'integrity'

                ? 'bg-cyber-700 text-white shadow border border-cyber-600'

                : 'text-slate-400 hover:text-slate-200 hover:bg-cyber-850'

            }`}

          >



            <Lock className="w-3.5 h-3.5 text-emerald-400" />



            <span>Integrity Check</span>



            {dataAvailable && quickIntegrity && (



              <span

                className={`text-[9px] px-1 rounded uppercase font-bold ${

                  quickIntegrity.status === 'VALID'

                    ? 'text-emerald-400'

                    : 'text-rose-400'

                }`}

              >

                {quickIntegrity.status}

              </span>



            )}



          </button>



        </div>



      </header>



      {/* Main page content */}

      <main className="flex-1 max-w-7xl w-full mx-auto p-4 sm:p-6">



        {!backendOnline && sessionsError && (



          <div

            role="alert"

            className="mb-4 rounded-xl border border-rose-800 bg-rose-950/40 p-4 text-xs text-rose-200"

          >

            The recording system is disconnected.

            Previously loaded activity may be out of date.

          </div>



        )}



        {activeTab === 'overview' && (



          <OverviewPage

            sessions={sessions}

            backendConnected={backendOnline}

            onExploreSession={handleExploreFromOverview}

            onNavigateToSessions={() => setActiveTab('explorer')}

          />



        )}



        {activeTab === 'explorer' && (



          <SessionExplorer

            sessions={sessions}

            selectedSessionId={selectedSession?.session_id || null}

            loading={loadingSessions}

            error={sessionsError}

            onSelectSession={handleSelectSession}

            onRefresh={fetchSessions}

          />



        )}



        {activeTab === 'timeline' && (



          <EventTimeline

            events={events}

            session={selectedSession}

            loading={loadingEvents}

            error={eventsError}

            selectedEventId={selectedEventId}

            onSelectEvent={(eventId) => setSelectedEventId(eventId)}

            onRefresh={() => {

              if (selectedSession?.session_id) {

                fetchEventsForSession(selectedSession.session_id);

              }

            }}

          />



        )}



        {activeTab === 'integrity' && (



          <IntegrityPanel

            session={selectedSession}

            onRefreshParent={() => {

              if (selectedSession?.session_id) {

                fetchEventsForSession(selectedSession.session_id);

              }

            }}

          />



        )}



      </main>



      {/* Detailed event inspector */}

      <EventInspector

        eventId={selectedEventId}

        onClose={() => setSelectedEventId(null)}

        onSelectEventId={(id) => setSelectedEventId(id)}

      />



      {/* Footer */}

      <footer className="border-t border-cyber-800 bg-cyber-900/60 px-6 py-4 text-xs font-mono text-slate-500">



        <div className="max-w-7xl mx-auto flex flex-col sm:flex-row items-center justify-between gap-2">



          <span>

            AI Insight — AI Monitoring and Verification

          </span>



          <span className="flex items-center space-x-1.5">



            <span

              className={

                dataAvailable

                  ? 'w-1.5 h-1.5 rounded-full bg-emerald-400'

                  : 'w-1.5 h-1.5 rounded-full bg-rose-500'

              }

            />



            <span>

              {dataAvailable ? 'System Online' : 'System Unavailable'}

            </span>



          </span>



        </div>



      </footer>



    </div>

  );

};



export default App;