        // Geometric expansion towards the directional caps. Distribute pressure
        // on a smooth field; add prescribed axial pulls at free ends. No skin forces.
        if(pass>=160 && pass<passes-360) {
            const double ramp=min(1.,min((pass-160)/100.,(passes-360-pass)/150.));
            if (pass%8==0) {
                fill(force.begin(),force.end(),V{});
                for (int j=0;j<faces;++j) {
                    const int* t=tri+3*j;
                    V normal=(x[t[1]]-x[t[0]]).cross(x[t[2]]-x[t[0]]);
                    if(norm2(normal)<1e-16) continue;
                    normal=normal*(1./sqrt(norm2(normal)));
                    for(int i=0;i<3;++i) force[t[i]]=force[t[i]]+normal;
                }
                for(int i=0;i<n;++i) force[i]=force[i]*(.007/degree[i])+axial[i];
                for(int smooth=0;smooth<6;++smooth) {
                    fill(sum.begin(),sum.end(),V{});
                    for(int j=0;j<count;++j) {
                        int a=edges[2*j],b=edges[2*j+1];
                        sum[a]=sum[a]+force[b];
                        sum[b]=sum[b]+force[a];
                    }
                    for(int i=0;i<n;++i) force[i]=force[i]*.35+sum[i]*(.65/degree[i]);
                }
            }
            for(int i=0;i<n;++i) x[i]=x[i]+force[i]*ramp;
        }
