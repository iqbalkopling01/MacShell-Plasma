import importlib.util
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

spec=importlib.util.spec_from_file_location('glass',Path(__file__).parents[1]/'glass.py'); glass=importlib.util.module_from_spec(spec); spec.loader.exec_module(glass)

class GlassTests(unittest.TestCase):
    def test_preferences_partial_and_bounds(self):
        p=glass.normalize({'renderer':'advanced','profile':'ultra'})
        q=glass.normalize({'options':{'blur':999,'radius':float('nan')}},p)
        self.assertEqual(q['renderer'],'advanced'); self.assertEqual(q['options']['blur'],16); self.assertEqual(q['options']['radius'],1)
        self.assertEqual(p['options']['blur'],8)
    def test_persistence_and_fallback(self):
        with tempfile.TemporaryDirectory() as tmp, patch.dict(os.environ,{'MACSHELL_PLASMA_CONFIG_DIR':tmp}):
            glass.save(glass.config_path(),glass.normalize({'renderer':'advanced','profile':'ultra'}))
            c=glass.Controller()
            with patch('builtins.print'):
                self.assertEqual(c.emit(),'native')
                c.available=True; self.assertEqual(c.emit(),'native')
                c.active_regions=['dock']; self.assertEqual(c.emit(),'advanced')
                c.suspended=True; self.assertEqual(c.emit(),'translucent'); c.suspended=False
                c.preferences['profile']='gaming'; self.assertEqual(c.emit(),'translucent')
                c.preferences['profile']='balanced'; c.preferences['renderer']='translucent'; self.assertEqual(c.emit(),'translucent')
    def test_snapshot_replaces_and_never_trusts_pid(self):
        with tempfile.TemporaryDirectory() as tmp, patch.dict(os.environ,{'MACSHELL_PLASMA_CONFIG_DIR':tmp}):
            c=glass.Controller(); c.schedule=lambda:None
            c.message({'op':'surfaces','surfaces':[{'id':'dock','pid':1},{'id':'hidden','visible':False}]})
            self.assertEqual(list(c.surfaces),['dock']); self.assertEqual(c.pid,os.getppid())
            c.message({'op':'surfaces','surfaces':[]}); self.assertEqual(c.surfaces,{})

    def test_pending_surface_is_removed_and_parent_pid_is_used(self):
        import types
        with tempfile.TemporaryDirectory() as tmp, patch.dict(os.environ,{'MACSHELL_PLASMA_CONFIG_DIR':tmp}):
            c=glass.Controller(); c.preferences=glass.normalize({'renderer':'advanced','profile':'ultra'}); c.available=True
            calls=[]
            c.dbus=types.SimpleNamespace(UInt32=int,Dictionary=lambda data,signature:dict(data))
            c.endpoint=types.SimpleNamespace(RegisterSurface=lambda key,data,**kw:calls.append(('register',key,data)) or False,UnregisterSurface=lambda key,**kw:calls.append(('remove',key)),Status=lambda **kw:{'available':True,'activeRegions':[]})
            c.surfaces={'dock':{'id':'dock','pid':1,'windowTitle':'MacShell Dock','radius':20,'width':100,'height':50}}
            with patch('builtins.print'):
                c.sync(); c.surfaces={}; c.sync()
            self.assertEqual(calls[0][2]['pid'],os.getppid()); self.assertEqual(calls[0][2]['windowTitle'],'MacShell Dock')
            self.assertEqual(calls[0][2]['radius'],20); self.assertEqual(calls[1],('remove','dock'))

    def test_approved_fresh_login_can_select_advanced_without_loaded_effect(self):
        with tempfile.TemporaryDirectory() as tmp, patch.dict(os.environ,{'MACSHELL_PLASMA_CONFIG_DIR':tmp}):
            c=glass.Controller()
            import sys
            sys.path.insert(0,str(Path(__file__).parents[2]/'packaging'))
            import renderer
            with patch.object(renderer,'approved',return_value=True) as approved:
                c.refresh_eligibility(); c.refresh_eligibility()
                self.assertEqual(approved.call_count,1)
                with patch('builtins.print'):
                    self.assertEqual(c.emit(),'native')
                    state=json.loads(c.last)
                    self.assertTrue(state['advancedAvailable']); self.assertFalse(state['rendererRunning']); self.assertEqual(state['rendererError'],'')
                    c.preferences=glass.normalize({'renderer':'advanced','profile':'ultra'})
                    self.assertEqual(c.emit(),'native')
                    c.available=True; self.assertEqual(c.emit(),'native')
                    c.active_regions=['dock']; self.assertEqual(c.emit(),'advanced')
                (Path(tmp)/'renderer-install.json').write_text('{}')
                c.refresh_eligibility(); self.assertEqual(approved.call_count,2)

    def test_explicit_retry_reloads_once_and_failed_reload_stays_native(self):
        import types
        from unittest.mock import Mock
        with tempfile.TemporaryDirectory() as tmp, patch.dict(os.environ,{'MACSHELL_PLASMA_CONFIG_DIR':tmp}):
            c=glass.Controller(); c.schedule=lambda:None; c.eligible=True
            c.refresh_eligibility=lambda:None
            c.endpoint=types.SimpleNamespace(ClearSurfaces=Mock())
            effects=types.SimpleNamespace(unloadEffect=Mock(return_value=None),loadEffect=Mock(return_value=False))
            c.bus=types.SimpleNamespace(get_object=lambda *args:effects)
            c.dbus=types.SimpleNamespace(Interface=lambda obj,interface:obj)
            c.message({'op':'preferences','renderer':'advanced','profile':'ultra'})
            c.retry_failed_effect(); c.retry_failed_effect()
            effects.unloadEffect.assert_called_once(); effects.loadEffect.assert_called_once()
            self.assertFalse(c.retry_requested); self.assertTrue(c.load_attempted)
            with patch('builtins.print'): self.assertEqual(c.emit(),'native')
    def test_context_failure_does_not_reload_on_options_or_without_approval(self):
        import types
        from unittest.mock import Mock
        with tempfile.TemporaryDirectory() as tmp, patch.dict(os.environ,{'MACSHELL_PLASMA_CONFIG_DIR':tmp}):
            c=glass.Controller(); c.schedule=lambda:None; c.endpoint=object()
            c.refresh_eligibility=lambda:None
            c.bus=types.SimpleNamespace(get_object=Mock(side_effect=AssertionError('must not reload')))
            c.message({'op':'preferences','options':{'tint':.2}}); c.retry_failed_effect()
            self.assertFalse(c.retry_requested)
            c.message({'op':'preferences','renderer':'advanced','profile':'ultra'}); c.retry_failed_effect()
            self.assertFalse(c.retry_requested); c.bus.get_object.assert_not_called()

    def test_explicit_retry_restores_available_renderer_after_success(self):
        import types
        from unittest.mock import Mock
        with tempfile.TemporaryDirectory() as tmp, patch.dict(os.environ,{'MACSHELL_PLASMA_CONFIG_DIR':tmp}):
            c=glass.Controller(); c.schedule=lambda:None; c.eligible=True; c.refresh_eligibility=lambda:None
            c.endpoint=types.SimpleNamespace(ClearSurfaces=Mock())
            effects=types.SimpleNamespace(unloadEffect=Mock(return_value=None),loadEffect=Mock(return_value=True))
            c.bus=types.SimpleNamespace(get_object=lambda *args:effects); c.dbus=types.SimpleNamespace(Interface=lambda obj,interface:obj)
            c.connect=Mock(side_effect=lambda:setattr(c,'available',True))
            c.message({'op':'preferences','renderer':'advanced','profile':'ultra'}); c.retry_failed_effect()
            c.connect.assert_called_once(); effects.loadEffect.assert_called_once()
            with patch('builtins.print'):
                self.assertEqual(c.emit(),'native')
                c.active_regions=['dock']; self.assertEqual(c.emit(),'advanced')

    def test_registration_bootstraps_before_ack_and_suspension_unregisters(self):
        import types
        with tempfile.TemporaryDirectory() as tmp, patch.dict(os.environ,{'MACSHELL_PLASMA_CONFIG_DIR':tmp}):
            c=glass.Controller(); c.preferences=glass.normalize({'renderer':'advanced','profile':'ultra'}); c.available=True
            c.dbus=types.SimpleNamespace(UInt32=int,Dictionary=lambda data,signature:dict(data))
            registered={}; calls=[]
            def register(key,data,**kw): registered[key]=data; calls.append(('register',key)); return True
            def unregister(key,**kw): registered.pop(key,None); calls.append(('unregister',key))
            c.endpoint=types.SimpleNamespace(RegisterSurface=register,UnregisterSurface=unregister,
                Status=lambda **kw:{'available':True,'registered':len(registered),'activeRegions':list(registered),'reason':'ready'})
            c.surfaces={'dock':{'id':'dock','radius':20,'width':100,'height':50}}
            with patch('builtins.print'):
                self.assertEqual(c.emit(),'native')
                self.assertFalse(json.loads(c.last)['rendererRunning'])
                c.sync()
                self.assertEqual(calls,[('register','dock')]); self.assertEqual(c.emit(),'advanced')
                c.suspended=True; c.sync()
                self.assertEqual(calls[-1],('unregister','dock')); self.assertEqual(c.active_regions,[])
                self.assertFalse(json.loads(c.last)['rendererRunning'])
                c.suspended=False; c.sync()
                self.assertEqual(calls[-1],('register','dock')); self.assertEqual(c.emit(),'advanced')

    def test_loaded_but_blocked_effect_reports_native_with_empty_ack(self):
        with tempfile.TemporaryDirectory() as tmp, patch.dict(os.environ,{'MACSHELL_PLASMA_CONFIG_DIR':tmp}):
            c=glass.Controller(); c.preferences=glass.normalize({'renderer':'advanced','profile':'ultra'})
            c.available=True; c.reason='locked, fullscreen or compositor effect'
            with patch('builtins.print'): self.assertEqual(c.emit(),'native')
            state=json.loads(c.last)
            self.assertTrue(state['rendererLoaded']); self.assertFalse(state['rendererRunning'])
            self.assertTrue(state['advancedAvailable']); self.assertEqual(state['activeRegions'],[])

    def test_service_epoch_invalidates_same_kwin_owner_and_replays(self):
        import types
        from unittest.mock import Mock
        with tempfile.TemporaryDirectory() as tmp, patch.dict(os.environ,{'MACSHELL_PLASMA_CONFIG_DIR':tmp}):
            c=glass.Controller(); c.preferences=glass.normalize({'renderer':'advanced','profile':'ultra'})
            c.available=True; c.owner=':1.4'; c.endpoint=object(); c.sent={'dock':{}}; c.attempted={'dock'}; c.active_regions=['dock']
            idle=[]; c.GLib=types.SimpleNamespace(idle_add=idle.append)
            with patch('builtins.print'):
                c.service_owner_changed('org.macshell.Refraction',':1.4','')
                self.assertEqual(c.emit(),'native'); self.assertEqual(c.active_regions,[])
                self.assertEqual(c.sent,{}); self.assertEqual(c.attempted,set()); self.assertTrue(c.load_attempted)
                self.assertEqual(idle,[])
                c.service_owner_changed('org.macshell.Refraction','',':1.4')
            self.assertIsNone(c.owner); self.assertEqual(len(idle),1)
            c.connect=Mock(); c.sync=Mock(); self.assertFalse(idle[0]())
            c.connect.assert_called_once(); c.sync.assert_called_once()

    def test_true_liquid_glass_mode_balanced_alias_and_fill_rate_saver(self):
        import types
        with tempfile.TemporaryDirectory() as tmp, patch.dict(os.environ,{'MACSHELL_PLASMA_CONFIG_DIR':tmp}):
            p=glass.normalize({'renderer':'balanced','profile':'balanced'})
            self.assertEqual(p['renderer'],'native')
            tlg=glass.normalize({'renderer':'true-liquid-glass','profile':'ultra','options':{'dispersion':9.0,'rimWidth':22}})
            self.assertEqual(tlg['renderer'],'true-liquid-glass')
            self.assertEqual(tlg['options']['dispersion'],3.0)
            c=glass.Controller(); c.preferences=tlg; c.available=True
            c.dbus=types.SimpleNamespace(UInt32=int,Dictionary=lambda data,signature:dict(data))
            sent={}
            c.endpoint=types.SimpleNamespace(
                RegisterSurface=lambda key,data,**kw:sent.setdefault(key,data) and True,
                UnregisterSurface=lambda key,**kw:sent.pop(key,None),
                Status=lambda **kw:{'available':True,'registered':len(sent),'activeRegions':list(sent),'reason':'ready'},
            )
            c.surfaces={
                'dock':{'id':'dock','radius':22,'width':460,'height':80},
                'cc':{'id':'cc','radius':22,'width':400,'height':420},
            }
            with patch('builtins.print'):
                c.sync()
                self.assertEqual(c.emit(),'true-liquid-glass')
            self.assertEqual(sent['dock']['materialStyle'],1)
            self.assertFalse(sent['dock']['largeSurface'])
            self.assertEqual(sent['cc']['materialStyle'],1)
            self.assertTrue(sent['cc']['largeSurface'])

    def test_clear_vs_tinted_glass_variant_modulates_surface_uniforms(self):
        import types
        with tempfile.TemporaryDirectory() as tmp, patch.dict(os.environ,{'MACSHELL_PLASMA_CONFIG_DIR':tmp}):
            clear_pref = glass.normalize({'renderer':'true-liquid-glass','profile':'ultra','variant':'clear'})
            tinted_pref = glass.normalize({'variant':'tinted'}, clear_pref)
            self.assertEqual(clear_pref['variant'], 'clear')
            self.assertEqual(tinted_pref['variant'], 'tinted')
            # Raw slider options stay untouched
            self.assertEqual(clear_pref['options']['tint'], tinted_pref['options']['tint'])

            c = glass.Controller(); c.available = True
            c.dbus = types.SimpleNamespace(UInt32=int, Dictionary=lambda data,signature:dict(data))
            sent = {}
            c.endpoint = types.SimpleNamespace(
                RegisterSurface=lambda key,data,**kw: (sent.__setitem__(key, dict(data)) or True),
                UnregisterSurface=lambda key,**kw: sent.pop(key, None),
                Status=lambda **kw: {'available':True,'registered':len(sent),'activeRegions':list(sent),'reason':'ready'},
            )
            c.surfaces = {'dock': {'id':'dock','radius':22,'width':460,'height':80}}
            with patch('builtins.print'):
                c.preferences = clear_pref; c.sync()
                clear_sent = dict(sent['dock'])
                c.preferences = tinted_pref; c.sync()
                tinted_sent = dict(sent['dock'])
            self.assertGreater(tinted_sent['tint'], clear_sent['tint'])
            self.assertLess(tinted_sent['transparency'], clear_sent['transparency'])
            self.assertGreater(clear_sent['highlight'], tinted_sent['highlight'])

    def test_morph_subrects_and_per_region_blend_radius_survive_option_merge(self):
        # P0.3: Spotlight morph descriptors carry sub0..sub3 + a per-region
        # blendRadius; the global options merge must not overwrite the latter.
        import types
        with tempfile.TemporaryDirectory() as tmp, patch.dict(os.environ,{'MACSHELL_PLASMA_CONFIG_DIR':tmp}):
            c=glass.Controller(); c.preferences=glass.normalize({'renderer':'true-liquid-glass','profile':'ultra'}); c.available=True
            sent={}
            c.dbus=types.SimpleNamespace(UInt32=int,Dictionary=lambda data,signature:dict(data))
            c.endpoint=types.SimpleNamespace(
                RegisterSurface=lambda key,data,**kw:(sent.__setitem__(key,dict(data)) or True),
                UnregisterSurface=lambda key,**kw:sent.pop(key,None),
                Status=lambda **kw:{'available':True,'registered':len(sent),'activeRegions':list(sent),'reason':'ready'})
            c.surfaces={'spot':{'id':'spot','radius':32,'width':656,'height':220,'blendRadius':28,
                'subCount':2,'sub0X':8,'sub0Y':8,'sub0W':640,'sub0H':48,'sub0R':24,
                'sub1X':0,'sub1Y':56,'sub1W':656,'sub1H':164,'sub1R':32}}
            with patch('builtins.print'):
                c.sync()
            fields=sent['spot']
            self.assertEqual(fields['blendRadius'],28)
            self.assertEqual(fields['subCount'],2)
            self.assertEqual((fields['sub0W'],fields['sub0H'],fields['sub0R']),(640,48,24))
            self.assertEqual((fields['sub1Y'],fields['sub1H'],fields['sub1R']),(56,164,32))
            self.assertEqual(fields['materialStyle'],1)

    def test_advanced_renderer_strips_morph_subrects_so_classic_bezel_never_clips_body(self):
        # Regression: in 0.3.0, materialStyle=0 (Advanced Glass) evaluates sub0 as the
        # full clipped bounds. Forwarding Spotlight resPanel's subCount=2 (sub0=48px pill,
        # sub1=results body) discarded the entire results body while keeping activeRegions
        # acknowledged (suppressing Native Blur). Advanced mode must strip subRects keys.
        import types
        with tempfile.TemporaryDirectory() as tmp, patch.dict(os.environ,{'MACSHELL_PLASMA_CONFIG_DIR':tmp}):
            c=glass.Controller(); c.preferences=glass.normalize({'renderer':'advanced','profile':'ultra'}); c.available=True
            sent={}
            c.dbus=types.SimpleNamespace(UInt32=int,Dictionary=lambda data,signature:dict(data))
            c.endpoint=types.SimpleNamespace(
                RegisterSurface=lambda key,data,**kw:(sent.__setitem__(key,dict(data)) or True),
                UnregisterSurface=lambda key,**kw:sent.pop(key,None),
                Status=lambda **kw:{'available':True,'registered':len(sent),'activeRegions':list(sent),'reason':'ready'})
            c.surfaces={'spot':{'id':'spot','radius':32,'width':656,'height':620,'blendRadius':28,
                'subCount':2,'sub0X':8,'sub0Y':8,'sub0W':640,'sub0H':48,'sub0R':24,
                'sub1X':0,'sub1Y':56,'sub1W':656,'sub1H':564,'sub1R':32}}
            with patch('builtins.print'):
                c.sync()
            fields=sent['spot']
            self.assertEqual(fields['materialStyle'],0)
            self.assertNotIn('subCount',fields)
            for k in list(fields):
                self.assertFalse(k.startswith('sub0') or k.startswith('sub1'), f'unexpected morph key {k} in advanced mode')

if __name__=='__main__': unittest.main()
