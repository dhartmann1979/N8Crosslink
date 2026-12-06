// Writes the codec's constant tables as Rust source (one-off port helper).
#include <cstdio>
#include <cstdint>
#include <cstring>
#include <cmath>
#include <string>
#include "tables.h"
#include "enc_tables.h"
#include "n8_pitch_net.h"
#include "analysis.h"
#include "decoder_tables.h"
using namespace halfrate;
static FILE* out;
static void f(float v){ if (v==0.0f && std::signbit(v)) fprintf(out,"-0.0"); else { char b[64]; snprintf(b,64,"%.9g",v); std::string s=b; if (s.find('.')==std::string::npos && s.find('e')==std::string::npos && s.find("inf")==std::string::npos && s.find("nan")==std::string::npos) s+=".0"; fputs(s.c_str(),out);} }
template<class T> static void ints(const char* name,const char* ty,const T* a,int n){ fprintf(out,"pub static %s: [%s; %d] = [",name,ty,n); for(int i=0;i<n;i++){ if(i%24==0) fprintf(out,"\n    "); fprintf(out,"%lld,",(long long)a[i]);} fprintf(out,"\n];\n\n"); }
static void floats(const char* name,const float* a,int n){ fprintf(out,"pub static %s: [f32; %d] = [",name,n); for(int i=0;i<n;i++){ if(i%8==0) fprintf(out,"\n    "); f(a[i]); fputs(", ",out);} fprintf(out,"\n];\n\n"); }
static void floats2(const char* name,const float* a,int rows,int cols){ fprintf(out,"pub static %s: [[f32; %d]; %d] = [",name,cols,rows); for(int r=0;r<rows;r++){ fprintf(out,"\n    ["); for(int c=0;c<cols;c++){ f(a[r*cols+c]); if(c+1<cols) fputs(", ",out);} fputs("],",out);} fprintf(out,"\n];\n\n"); }
static void hdr(const char* what){ fprintf(out,"// %s\n// Generated from the C++ sources (third_party/n8schicht-vocoder/src) by tools/gen_rust_tables.cc. Do not edit.\n// GPL-3.0-or-later.\n#![allow(clippy::all)]\n#![allow(clippy::excessive_precision)]\n\n",what); }
int main(int argc,char**argv){
  std::string dir=argv[1];
  out=fopen((dir+"/tables.rs").c_str(),"w"); hdr("Shared tables: cosine, Golay, codebooks, frame layout.");
  floats("COSINE",tables::kCosine,8192);
  fprintf(out,"pub static GOLAY_PARITY_ROWS: [u32; 12] = ["); for(int i=0;i<12;i++) fprintf(out,"0x%x, ",tables::kGolayParityRows[i]); fprintf(out,"];\n\n");
  fprintf(out,"pub static GOLAY_SYNDROME_CORRECTION: [u32; 2048] = ["); for(int i=0;i<2048;i++){ if(i%16==0) fprintf(out,"\n    "); fprintf(out,"0x%x, ",tables::kGolaySyndromeCorrection[i]);} fprintf(out,"\n];\n\n");
  floats("PITCH_FUNDAMENTAL",tables::kPitchFundamental,120);
  ints("PITCH_HARMONIC_COUNT","i32",tables::kPitchHarmonicCount,120);
  fprintf(out,"pub static VOICING_CODEBOOK: [[i32; 8]; 32] = ["); for(int r=0;r<32;r++){ fprintf(out,"\n    ["); for(int c=0;c<8;c++) fprintf(out,"%d%s",tables::kVoicingCodebook[r][c],c<7?", ":""); fputs("],",out);} fprintf(out,"\n];\n\n");
  fprintf(out,"pub static BAND_SIZES: [[i32; 4]; 57] = ["); for(int r=0;r<57;r++){ fprintf(out,"\n    ["); for(int c=0;c<4;c++) fprintf(out,"%d%s",tables::kBandSizes[r][c],c<3?", ":""); fputs("],",out);} fprintf(out,"\n];\n\n");
  floats("GAIN_CODEBOOK",tables::kGainCodebook,32);
  floats2("SHAPE_LOW",&tables::kShapeLowCodebook[0][0],512,3);
  floats2("SHAPE_HIGH",&tables::kShapeHighCodebook[0][0],128,4);
  floats2("SHAPE_DETAIL1",&tables::kShapeDetail1Codebook[0][0],32,4);
  floats2("SHAPE_DETAIL2",&tables::kShapeDetail2Codebook[0][0],16,4);
  floats2("SHAPE_DETAIL3",&tables::kShapeDetail3Codebook[0][0],16,4);
  floats2("SHAPE_DETAIL4",&tables::kShapeDetail4Codebook[0][0],8,4);
  fprintf(out,"pub static INVERSE_DCT: [[[f32; 18]; 18]; 17] = [");
  for(int n=0;n<17;n++){ fprintf(out,"\n    ["); for(int i=0;i<18;i++){ fprintf(out,"\n        ["); for(int k=0;k<18;k++){ f(tables::kInverseDct[n][i][k]); if(k<17) fputs(", ",out);} fputs("],",out);} fputs("\n    ],",out);} fprintf(out,"\n];\n\n");
  floats("HALF_LOG2_COUNT",tables::kHalfLog2Count,64);
  floats("RECIPROCAL_COUNT",tables::kReciprocalCount,64);
  ints("FIELD_WIDTH","i32",tables::kFieldWidth,9);
  fprintf(out,"pub static FIELD_BIT_POSITION: [[u8; 9]; 9] = ["); for(int r=0;r<9;r++){ fprintf(out,"\n    ["); for(int c=0;c<9;c++) fprintf(out,"%d%s",tables::kFieldBitPosition[r][c],c<8?", ":""); fputs("],",out);} fprintf(out,"\n];\n");
  fclose(out);

  out=fopen((dir+"/enc_tables.rs").c_str(),"w"); hdr("Encoder tables: analysis windows, voicing thresholds, grid bins, pitch network.");
  floats("LONG_WINDOW",tables::kLongWindow,256);
  floats("SHORT_WINDOW",tables::kShortWindow,160);
  ints("VOICING_ROW_START","i32",tables::kVoicingRowStart,9);
  floats("VOICING_THRESHOLD_BASE",tables::kVoicingThresholdBase,72);
  floats("VOICING_THRESHOLD_SLOPE",tables::kVoicingThresholdSlope,72);
  floats("RESCORE_BAND_EDGE",tables::kRescoreBandEdge,18);
  ints("GRID_FIRST_HARMONIC","i16",enc::kGridFirstHarmonic,121);
  ints("GRID_FIRST_BIN","u8",enc::kGridFirstBin,enc::kGridHarmonics);
  ints("GRID_BIN_COUNT","u8",enc::kGridBinCount,enc::kGridHarmonics);
  ints("NET_USED_FEATURE","i16",tables::kNetUsedFeature,tables::kNetUsedFeatures);
  floats("NET_USED_MEAN",tables::kNetUsedMean,tables::kNetUsedFeatures);
  floats("NET_USED_INV_STD",tables::kNetUsedInvStd,tables::kNetUsedFeatures);
  ints("NET_INPUT_FRAME","u8",tables::kNetInputFrame,tables::kNetSparseInputs);
  ints("NET_INPUT_SLOT","u8",tables::kNetInputSlot,tables::kNetSparseInputs);
  ints("NET_W1","i8",tables::kNetW1,160*tables::kNetSparseInputs);
  floats("NET_BIAS1",tables::kNetBias1,160);
  floats("NET_SCALE1",tables::kNetScale1,160);
  ints("NET_W2","i8",tables::kPitchNetWeights2,96*160);
  floats("NET_BIAS2",tables::kPitchNetBias2,96);
  floats("NET_SCALE2",tables::kPitchNetScale2,96);
  ints("NET_W3","i8",tables::kPitchNetWeights3,121*96);
  floats("NET_BIAS3",tables::kPitchNetBias3,121);
  floats("NET_SCALE3",tables::kPitchNetScale3,121);
  fclose(out);

  out=fopen((dir+"/dec_tables.rs").c_str(),"w"); hdr("Decoder tables: harmonic classes, phase taps, tones.");
  fprintf(out,"pub static HARMONIC_CLASS: [[u8; 16]; 32] = ["); for(int r=0;r<32;r++) fprintf(out,"\n    *b\"%.16s\",",dec::tables::kHarmonicClass[r]); fprintf(out,"\n];\n\n");
  floats("PHASE_TAP_WEIGHT",dec::tables::kPhaseTapWeight,33);
  floats("KEYPAD_LOW",dec::tables::kKeypadLow,4);
  floats("KEYPAD_HIGH",dec::tables::kKeypadHigh,4);
  ints("KEYPAD_LOW_INDEX","usize",dec::tables::kKeypadLowIndex,16);
  ints("KEYPAD_HIGH_INDEX","usize",dec::tables::kKeypadHighIndex,16);
  floats("TONE_SET_LOW",dec::tables::kToneSetLow,4);
  floats("TONE_SET_HIGH",dec::tables::kToneSetHigh,4);
  fprintf(out,"pub static TONE_SET_INDEX: [[usize; 2]; 16] = ["); for(int r=0;r<16;r++) fprintf(out,"[%d, %d], ",dec::tables::kToneSetIndex[r][0],dec::tables::kToneSetIndex[r][1]); fprintf(out,"];\n");
  fclose(out);
}
