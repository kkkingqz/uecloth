#include "triangle-pairs.h"
int main(int argc,char** argv) {
    const bool layers=argc>1 && strcmp(argv[1],"--layers")==0;
    const bool zones=argc>1 && strcmp(argv[1],"--zones")==0;
    const int frames=zones?421:356;
    for(int arg=(layers||zones)?2:1;arg<argc;arg++) {
        FILE* file=fopen(argv[arg],"rb");
        if(!file || fseek(file,0,SEEK_END)) return 1;
        const bool inner=layers && ftell(file)==356*1704*3*sizeof(float);
        const int cols=zones && ftell(file)==421*18*64*3*sizeof(float)?64:32;
        rewind(file);
        const int stride=(zones?18*cols:inner?1704:1200)*3;
        vector<float> points(frames*stride);
        if(!file || fread(points.data(),sizeof(float),points.size(),file)!=points.size() || fgetc(file)!=EOF) return 1;
        fclose(file);
        vector<array<int,6>> result(frames);
        #pragma omp parallel for
        for(int frame=0;frame<frames;frame++) {
            auto data=&points[frame*stride];
            auto skin=zones?surface(data,0,13,cols):surface(data,0,29);
            auto cloth=zones?surface(data,13,5,cols):surface(data,29,21);
            result[frame]={pairs(skin,cloth),pairs(cloth,cloth),pairs(skin,skin)};
            if(inner) {
                auto liner=surface(data,50,21);
                result[frame][3]=pairs(skin,liner);
                result[frame][4]=pairs(liner,cloth);
                result[frame][5]=pairs(liner,liner);
            }
        }
        for(auto& n:result) {
            printf("%s,%d,%d,%d",argv[arg],n[0],n[1],n[2]);
            if(layers) printf(",%d,%d,%d",n[3],n[4],n[5]);
            putchar('\n');
        }
    }
}
