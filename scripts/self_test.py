"""Synthetic regression tests. Native Windows and real Illustrator are NOT tested here."""
import io,json,tempfile,unittest,zipfile,os
from pathlib import Path
import numpy as np
from PIL import Image
import cairosvg
from project import CONFIG,allocate,preflight,guard,digest,manifest,verify,find_existing
from vector_audit import audit
from quality import compare,run,mask_iou
from select_version import select
from illustrator_job import generate,check_log
from package_project import pack

class StudioTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.p=Path(self.tmp.name);self.root=self.p/'root';self.root.mkdir()
    def tearDown(self):self.tmp.cleanup()
    def svg(self,name,body):
        p=self.p/name;p.write_text('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 64 64" width="64" height="64">'+body+'</svg>');return p
    def raster(self,svg,name='ref.png'):
        p=self.p/name;cairosvg.svg2png(url=str(svg),write_to=str(p));return p
    def source(self):return self.raster(self.svg('ref.svg','<rect id="square" x="10" y="10" width="40" height="40" fill="#345678"/>'))
    def alloc(self):return Path(allocate(self.root,'test',self.source(),{k:k for k in CONFIG['roles']})['project'])
    def test_01_simple_exact(self):
        s=self.svg('a.svg','<circle cx="32" cy="32" r="20" fill="#123456"/>');r=run(self.raster(s),s,self.p/'qa');self.assertEqual(r['canvas']['exact_rgba_percent'],100);self.assertEqual(r['canvas']['ssim'],1)
    def test_02_complex_multicolor(self):
        s=self.svg('a.svg','<g id="mark"><path d="M5 5 L55 12 Q60 35 20 60Z" fill="#123abc"/><rect x="10" y="20" width="20" height="30" rx="4" fill="orange"/><ellipse cx="28" cy="25" rx="8" ry="4" fill="white"/></g>');r=run(self.raster(s),s,self.p/'qa');self.assertEqual(r['canvas']['exact_rgba_percent'],100);self.assertEqual(r['audit']['counts']['path'],1)
    def test_03_gradient(self):
        s=self.svg('a.svg','<defs><linearGradient id="grad"><stop offset="0" stop-color="red"/><stop offset="1" stop-color="blue"/></linearGradient></defs><rect width="64" height="64" fill="url(#grad)"/>');self.assertEqual(run(self.raster(s),s,self.p/'qa')['canvas']['tolerance_match_percent'],100)
    def test_04_outlined_letter(self):
        s=self.svg('a.svg','<path id="A" d="M12 56 L26 8 H38 L52 56 H40 L37 43 H27 L24 56Z M30 32H34L32 22Z" fill-rule="evenodd"/>');r=run(self.raster(s),s,self.p/'qa');self.assertEqual(r['audit']['live_text'],0);self.assertEqual(r['canvas']['exact_rgba_percent'],100)
    def test_05_icons_components(self):
        s=self.svg('a.svg','<g id="left"><rect x="4" y="4" width="20" height="20"/></g><g id="right"><circle cx="48" cy="48" r="10"/></g>');ref=self.raster(s);rg=self.p/'regions.json';rg.write_text(json.dumps([{'id':'left','bbox':[0,0,28,28]},{'id':'right','bbox':[35,35,64,64]}]));r=run(ref,s,self.p/'qa',rg);self.assertEqual(len(r['components']),2);self.assertEqual(r['foreground_roi']['tolerance_match_percent'],100)
    def test_06_alpha_hole(self):
        s=self.svg('a.svg','<path d="M4 4H60V60H4Z M20 20H44V44H20Z" fill-rule="evenodd"/>');ref=self.raster(s);self.assertEqual(Image.open(ref).getpixel((32,32))[3],0);r=run(ref,s,self.p/'qa');self.assertEqual(r['canvas']['alpha_iou'],1)
    def test_07_mismatch(self):
        ref=self.source();s=self.svg('different.svg','<rect x="13" y="10" width="40" height="40" fill="red"/>');r=run(ref,s,self.p/'qa');self.assertLess(r['canvas']['tolerance_match_percent'],99);self.assertGreater(r['canvas']['mean_delta_e00'],1)
    def test_08_selection_correction(self):
        ref=self.source();s=self.svg('bad.svg','<rect x="13" y="10" width="40" height="40" fill="#345678"/>');g=self.svg('good.svg','<rect x="10" y="10" width="40" height="40" fill="#345678"/>');rg=self.p/'regions.json';rg.write_text(json.dumps([{'id':'square','bbox':[5,5,60,60],'source_mask':'source-mask.png'}]));Image.open(ref).getchannel('A').save(self.p/'source-mask.png');rows=[]
        for i,c in enumerate([s,g]):
            md=self.p/f'mask{i}';md.mkdir();Image.open(self.raster(c,f'c{i}.png')).getchannel('A').save(md/'square.png');rows.append(run(ref,c,self.p/f'qa{i}',rg,candidate_masks=md))
        self.assertEqual(select(rows)['best_index'],1);self.assertEqual(select(rows)['next'],'METRIC_TARGETS_MET_VISUAL_REVIEW_REQUIRED');self.assertEqual(rows[1]['components'][0]['shape_iou'],1)
        with self.assertRaises(ValueError):select([rows[0],rows[0]])
    def test_09_raster_reject(self):
        for i,body in enumerate(['<image href="data:image/png;base64,AA"/>','<image href="foo.png"/>','<rect width="10" height="10" fill="url(https://example.com/x)"/>','<script/>','<rect id="x"/><rect id="x"/>']):self.assertEqual(audit(self.svg(f'b{i}.svg',body))['status'],'FAILED')
    def test_10_illustrator_generation_and_negative_log(self):
        p=self.alloc();s=p/'Work'/'master.svg';s.write_text(self.svg('t.svg','<circle cx="32" cy="32" r="20"/>').read_text());ai=p/'Master'/'a.ai';png=p/'Preview'/'a.png';log=p/'Logs'/'ai.log';jsx=p/'Work'/'job.jsx';ps=p/'Work'/'job.ps1';r=generate(p,s,ai,png,log,jsx,ps,64,64,64,64);self.assertEqual(r['status'],'GENERATED_NOT_EXECUTED');self.assertIn('reopened.exportFile',jsx.read_text());self.assertFalse(ai.exists());log.write_text('RESULT=ERROR\n');
        with self.assertRaises(ValueError):check_log(log,ai,png,s,64,64)
    def test_11_local_integrity_and_collision(self):
        p=self.alloc();m=json.loads((p/'project.json').read_text());self.assertEqual(find_existing(self.root,m['reference_sha256']),[str(p)]);self.assertEqual(preflight(self.root)['status'],'WRITABLE');f=p/'Master'/'master.svg';f.write_text('svg');out=p/'Verification'/'manifest.json';self.assertEqual(manifest(self.root,p,out)['status'],'VERIFIED');f.write_text('changed');self.assertEqual(verify(p,out)['status'],'FAILED')
        with self.assertRaises(FileExistsError):manifest(self.root,p,out)
    def test_12_unavailable_root_and_outside_path(self):
        with self.assertRaises(FileNotFoundError):preflight(self.p/'missing')
        with self.assertRaises(ValueError):guard(self.root,self.p/'outside')
        self.assertFalse(CONFIG['fallback'])
    def test_13_symlink(self):
        if os.name=='nt':self.skipTest('requires symlink permission')
        (self.root/'link').symlink_to(self.p,target_is_directory=True)
        with self.assertRaises(ValueError):guard(self.root,self.root/'link'/'a')
    def test_14_archive(self):
        p=self.alloc();f=p/'Master'/'master.svg';f.write_text(self.svg('x.svg','<rect width="64" height="64"/>').read_text());m=p/'Verification'/'manifest.json';manifest(self.root,p,m);z=p/'Delivery'/'package.zip';r=pack(p,m,[str(f.relative_to(p))],z);self.assertEqual(r['status'],'ZIP_CRC_VERIFIED');self.assertIsNone(zipfile.ZipFile(z).testzip());
        with self.assertRaises(FileExistsError):pack(p,m,[str(f.relative_to(p))],z)
    def test_15_dimensions(self):
        with self.assertRaises(ValueError):compare(Image.new('RGBA',(32,32)),Image.new('RGBA',(32,33)))
    def test_16_hidden_rgb_and_alpha(self):
        a=Image.new('RGBA',(16,16),(255,0,0,0));b=Image.new('RGBA',(16,16),(0,0,255,0));m,_=compare(a,b);self.assertEqual(m['exact_rgba_percent'],0);self.assertEqual(m['tolerance_match_percent'],100)
    def test_17_opaque_iou(self):
        a=Image.new('RGBA',(16,16),'white');m,_=compare(a,a);self.assertIsNone(m['alpha_iou']);self.assertEqual(mask_iou(np.array([1,0],bool),np.array([1,1],bool)),.5)
    def test_18_mapping_collision(self):
        roles={k:k for k in CONFIG['roles']};roles['Work']='master'
        with self.assertRaises(ValueError):allocate(self.root,'x',self.source(),roles)
if __name__=='__main__':unittest.main(verbosity=2)
